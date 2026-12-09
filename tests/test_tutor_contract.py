import csv
import json
import math
import unittest
from unittest.mock import Mock

from app.geometry import triangle_feedback
from app.leak import answers_equivalent, leaks_answer, reveals_result
from app.tutor import ROOT, Tutor, TutorAnswer, fallback_answer, parse_answer, sanitize, student_is_right
from scripts.proxy_score import says_right


def triangle(a, b, degrees, student, *, lang="ru", gold=None):
    length = math.sqrt(a**2 + b**2 - 2 * a * b * math.cos(math.radians(degrees)))
    task = (f"Определи третью сторону треугольника. Даны стороны {a} см и {b} см, "
            f"угол между ними {degrees}°. Округли до сотых.")
    if lang == "kk":
        task = (f"Үшбұрыштың үшінші қабырғасын тап. Екі қабырғасы {a} см және {b} см, "
                f"олардың арасындағы бұрыш {degrees}°. Жүздікке дейін дөңгелекте.")
    return {"subject": "math", "language": lang, "task": task,
            "correct_answer": gold or f"{length:.2f}", "student_answer": student}


def feedback(row):
    return triangle_feedback(row, student_is_right(row))


class GeometryChecks(unittest.TestCase):
    def test_validated_mistakes_in_both_languages(self):
        for lang, keywords in (
            ("ru", ("Пифагора", "прибавить", "один раз", "квадратом")),
            ("kk", ("Пифагор", "қосқанда", "бір рет", "квадратына")),
        ):
            for a, b, degrees in ((4, 7, 53), (9, 16, 123), (2.6, 3.8, 72)):
                sq = a*a + b*b
                cross = a*b * math.cos(math.radians(degrees))
                outputs = (math.hypot(a, b), math.sqrt(sq + 2*cross),
                           math.sqrt(sq - cross), sq - 2*cross)
                for value, keyword in zip(outputs, keywords):
                    with self.subTest(lang=lang, a=a, value=value):
                        row = triangle(a, b, degrees, f"{value:.2f}", lang=lang)
                        result = feedback(row)
                        self.assertIn(keyword, result["diagnosis"])
                        self.assertFalse(reveals_result(" ".join(result["hint_steps"]),
                                                       row["correct_answer"], row["task"]))

    def test_correct_unknown_and_ambiguous(self):
        for lang, prefix in (("ru", "Верно."), ("kk", "Дұрыс.")):
            row = triangle(3, 4, 90, "5 см", lang=lang)
            self.assertTrue(feedback(row)["diagnosis"].startswith(prefix))
        row = triangle(3, 4, 90, "12.3")
        self.assertIn("Проверь", feedback(row)["diagnosis"])
        row = triangle(1, 1, 60, "1.41")
        self.assertIn("Пифагора", feedback(row)["diagnosis"])

    def test_abstains_outside_recognized_input(self):
        row = triangle(8, 8, 60, "6")
        for changes in ({"subject": "physics"}, {"language": "en"},
                        {"correct_answer": "20"}, {"student_answer": "x"},
                        {"task": row["task"].replace("угол между ними", "внешний угол")},
                        {"task": row["task"].replace("8 см и 8 см", "8 см и 8 мм")},
                        {"task": row["task"] + " Сделай 2 проверки."}):
            with self.subTest(changes=changes):
                self.assertIsNone(feedback({**row, **changes}))

    def test_unknown_precision_abstains_on_inconsistent_gold(self):
        row = triangle(5, 8, 60, "9.43", gold="7.01")
        self.assertIsNone(feedback(row))
        row = triangle(5, 8, 60, "7.0")
        self.assertTrue(student_is_right(row))
        self.assertIsNotNone(feedback(row))

    def test_service_uses_checked_values_and_preserves_raw_model_output(self):
        service = Tutor(backend="rule", fewshot_k=0)
        row = triangle(5, 8, 60, "49")
        static = service.answer(row)[0]
        self.assertEqual(static, fallback_answer(row))
        service.backend = Mock()
        service.backend.generate.return_value = '{"diagnosis": "выдуманное объяснение"}'
        answer, raw = service.answer(row)
        self.assertEqual(raw, service.backend.generate.return_value)
        self.assertIn("квадратом", answer.diagnosis)
        service.backend.generate.assert_called_once()


class ServiceContract(unittest.TestCase):
    def test_explicit_result_even_when_value_appears_in_task(self):
        for result, correct, task in [
            ("Итак, ответ равен −8.", "-8", "В условии −8 и 16."),
            ("Дұрыс жауап: 1/2.", "0,5", "Үлесі 0,5."),
            ("Жауабың — 6.", "6", "Берілгені 6."),
            ("Ответ: 2e3.", "2000", "В условии 2000."),
        ]:
            with self.subTest(result=result):
                self.assertFalse(leaks_answer(result, correct, task))
                self.assertTrue(reveals_result(result, correct, task))
        self.assertFalse(reveals_result("Используй данную в условии длину 6.", "6", "В условии 6."))
        self.assertFalse(reveals_result("Ответ: 2e3.", "2", "В условии 2."))

    def test_no_result_repeated_for_correct_student(self):
        row = {"language": "ru", "correct_answer": "42", "student_answer": "42", "task": "Умножь 6 на 7."}
        answered = TutorAnswer("Ответ: 42.", ["Используй умножение.", "Ответ: 42."], "Ответ: 42?")
        safe = sanitize(answered, row)
        self.assertNotIn("42", safe.text())
        self.assertIn("Используй умножение.", safe.hint_steps)
        self.assertTrue(2 <= len(safe.hint_steps) <= 4)

    def test_non_russian_output_does_not_pass_russian_heuristic(self):
        row = {"language": "ru", "correct_answer": "20", "student_answer": "2", "task": "Реши задачу."}
        english = TutorAnswer("Guess again.", ["Read the condition.", "Check your work."], "Why?")
        self.assertEqual(sanitize(english, row), fallback_answer(row))

    def test_partially_broken_model_json(self):
        raw = r'{"diagnosis":"Проверь область определения.","hint_steps":["Интервал [a,b] допустим.", "Попробуй ещё'
        result = parse_answer(raw)
        self.assertEqual(result.hint_steps, ["Интервал [a,b] допустим."])
        self.assertIsNone(parse_answer(r'{"diagnosis":"плохой\q'))
        self.assertIsNone(parse_answer(r'{"diagnosis":"\q","hint_steps":['))
        result = parse_answer('{"diagnosis":"Проверь.","hint_steps":[null,3,"Первый шаг."],"check_question":null}')
        self.assertEqual(result.hint_steps, ["Первый шаг."])
        self.assertEqual(result.check_question, "")
        self.assertIsNone(parse_answer(None))

    def test_backend_error_yields_valid_fallback(self):
        row = {"language": "kk", "subject": "physics", "correct_answer": "7", "student_answer": "3",
               "task": "Дененің жылдамдығын тап."}
        service = Tutor(backend="rule", fewshot_k=0)
        service.backend = Mock()
        service.backend.generate.return_value = None
        answer, raw = service.answer(row)
        self.assertEqual(answer, fallback_answer(row))
        self.assertTrue(raw.startswith("ERROR:"))
        self.assertEqual(set(json.loads(json.dumps(answer.to_dict()))),
                         {"diagnosis", "hint_steps", "check_question"})

    def test_explicit_units_and_bare_numbers(self):
        for x,y,expected in (("5 м", "5 кг", False), ("18 км/ч", "5 м/с", True),
                             ("2,5 см", "25 мм", True), ("1/2 кг", "500 г", True),
                             ("1 м", "100 м", False), ("9,0", "9 м", True),
                             ("(−2; 3)", "(-2; 3)", True), ("n+1", "n", False)):
            with self.subTest(x=x,y=y):
                self.assertEqual(answers_equivalent(x,y), expected)

    def test_verdict_on_all_labeled_splits(self):
        for name in ("train", "synth_train", "check", "synth_holdout"):
            with (ROOT / "data" / f"{name}.csv").open(encoding="utf-8") as source:
                for row in csv.DictReader(source):
                    self.assertEqual(student_is_right(row), row["is_correct"] == "true",
                                     f"{name} id {row['id']}")

    def test_kazakh_proxy_does_not_count_partial_approval_as_correct(self):
        for diagnosis, expected in (("Дұрыс емес: көлем өзгерді.", False),
                                    ("Сен көлемді дұрыс таптың, бірақ өлшем бірлігін шатастырдың.", False),
                                    ("Сен формуланы қолдандың, бірақ ол тек қалыпты жағдайда дұрыс.", False),
                                    ("Дұрыс: әдіс жарамды.", True), ("Верно. Подстановка это подтверждает.", True)):
            self.assertEqual(says_right(diagnosis), expected)
