import unittest
from copy import deepcopy

from app.trace_feedback import correct_trace_feedback
from app.tutor import TutorAnswer


def check(task, school, student, claim, lang="ru"):
    row = dict(subject="informatics", language=lang, task=task, correct_answer=str(school), student_answer=str(student))
    original = TutorAnswer(claim, ["Шаг A.", "Шаг B."], "Как проверить результат?")
    changed = deepcopy(original)
    correct_trace_feedback(row, changed)
    return original, changed


class TraceTests(unittest.TestCase):
    def test_literal_while_endpoints_both_languages(self):
        code = "s = 0\ni = 2\nwhile i <= 8:\n    s += i\n    i += 3\nprint(s)"
        for question, claim, lang in [
            ("Что выведет программа?", "Ты пропустил строку.", "ru"),
            ("Бағдарлама экранға қандай мән шығарады?", "Сен бір команданы өткізіп жібердің.", "kk"),
        ]:
            original, changed = check(question + "\n" + code, 15, 7, claim, lang)
            self.assertIn("«<=»", changed.diagnosis)
            self.assertEqual(original.hint_steps, changed.hint_steps)
            self.assertEqual(original.check_question, changed.check_question)

    def test_sequential_assignments_and_omission_repeated_in_prose(self):
        tasks = [
            ("Робот выполняет команды: y = 2; затем 4 раза повторяет сначала y = 3*y, потом y = y-2. Чему равно y после цикла?",
             "Ты остановил цикл на итерацию раньше.", "ru"),
            ("Бастапқыда y = 2; мына командалар 4 рет қайталанады: алдымен y = 3*y, содан кейін y = y-2. Циклден кейін y неге тең?",
             "Сен бір рет кем қайталадың.", "kk"),
        ]
        for task, claim, lang in tasks:
            old, new = check(task, 82, 162, claim, lang)
            self.assertIn("y = y - 2", new.diagnosis)
            self.assertEqual(new.hint_steps, old.hint_steps)
            _, correct_order = check(task, 82, -77, "Ты пропустил строку.", lang)
            # -77 does not correspond to any supported misconception.
            self.assertEqual(correct_order.diagnosis, "Ты пропустил строку.")

    def test_reversed_commands_and_fixed_repeat_boundary(self):
        task = "Какое значение будет выведено на экран?\nx = 2\nfor _ in range(3):\n    x += 1\n    x *= 2\nprint(x)"
        _, order = check(task, 30, 23, "Ты пропустил команду.")
        self.assertIn("местами", order.diagnosis)
        _, count = check(task, 30, 14, "Ты поменял местами команды.")
        self.assertIn("на один проход меньше", count.diagnosis)

    def test_ambiguity_and_unjustified_diagnosis_are_untouched(self):
        task = "Что выведет программа?\nx = 0\nfor _ in range(2):\n    x += 1\n    x += 1\nprint(x)"
        for altered, gold, pupil, claim in [
            (task, 4, 2, "Ты остановил цикл раньше."),  # dropping either line or one iteration
            (task, 4, 20, "Ты пропустил команду."), (task, 4, 4, "Ты пропустил команду."),
            (task, 40, 2, "Ты пропустил команду."),
            (task.replace("x += 1\nprint", "x *= 2\nprint"), 6, 4, "Сначала надо прочитать задание."),
        ]:
            old, new = check(altered, gold, pupil, claim)
            self.assertEqual(new, old)

    def test_valid_model_diagnosis_and_unrelated_content_stay_intact(self):
        task = "x = 1; трижды повтори сначала x = 2*x, потом x = x+1. Чему равно x после третьего повторения?"
        old, new = check(task, 15, 8, "Ты пропустил команду x = x + 1 при каждом проходе.")
        self.assertEqual(new, old)
        old, new = check(task.replace("третьего", "второго"), 15, 8, "Ты остановил цикл раньше.")
        self.assertEqual(new, old)

    def test_unsupported_syntax_undefined_names_and_bounds(self):
        prefix = "Что выведет программа?\nx = 1\n"
        for snippet in [
            "while x < 100:\n    x = x\nprint(x)",
            "while x < 300:\n    x += 1\nprint(x)",
            "for _ in range(2):\n    x += z\nprint(x)",
            "for x in range(2):\n    x += 1\nprint(x)",
            "for if in range(2):\n    x += 1\nprint(x)",
            "for _ in range(02):\n    x += 1\nprint(x)",
            "for _ in range(2):\n    x = import_module(x)\nprint(x)",
            "for _ in range(2):\n    if x:\n        x += 1\nprint(x)",
            "for _ in range(2):\n    x += 1\nprint(z)",
        ]:
            with self.subTest(snippet=snippet):
                old, new = check(prefix + snippet, 3, 2, "Ты пропустил строку.")
                self.assertEqual(new, old)
