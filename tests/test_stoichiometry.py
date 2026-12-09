import unittest
from copy import deepcopy

from app.stoichiometry import correct_excess_question
from app.tutor import TutorAnswer


def run(task, diagnosis, question, language="ru", subject="chemistry"):
    row = {"task": task, "subject": subject, "language": language}
    answer = TutorAnswer(diagnosis, ["Сравни отношения n/ν.", "Проверь единицы."], question)
    before = deepcopy(answer)
    correct_excess_question(row, answer)
    return before, answer


class StoichiometryTests(unittest.TestCase):
    def test_changes_only_contradictory_question_in_both_languages(self):
        cases = [
            ("ru", "3H₂ + N₂ → 2NH₃", "Верно: N₂ в недостатке, расчёт ведётся по нему.",
             "Сколько граммов N₂ останется в избытке?"),
            ("ru", "O2 + 2Mg -> 2MgO", "Лимитирующий реагент — Mg.", "Какая масса Mg останется в избытке?"),
            ("kk", "3S + 2Al → Al₂S₃ реакциясы", "Дұрыс: S жетіспейді, есеп сол бойынша жүргізіледі.",
             "S қанша грамы артық қалады?"),
            ("kk", "2Na + Cl₂ → 2NaCl", "Шектеуші реагент — Cl₂.", "Қанша грамм Cl2 артық қалады?"),
        ]
        for lang, task, diagnosis, question in cases:
            with self.subTest(lang=lang, task=task):
                before, after = run(task, diagnosis, question, lang)
                self.assertEqual(after.diagnosis, before.diagnosis)
                self.assertEqual(after.hint_steps, before.hint_steps)
                self.assertNotEqual(after.check_question, question)
                self.assertIn("коэффициент", after.check_question)
                corrected = deepcopy(after)
                correct_excess_question({"subject": "chemistry", "language": lang, "task": task}, after)
                self.assertEqual(after, corrected)

    def test_valid_hypothetical_and_ambiguous_questions_survive(self):
        task, diagnosis = "3H₂ + N₂ → 2NH₃", "N₂ в недостатке."
        for question in (
            "Сколько граммов H₂ останется в избытке?", "Сколько граммов N₂ останется после реакции?",
            "Останется ли N₂ в избытке?", "Сколько граммов N₂O останется в избытке?",
            "Если добавить N₂, сколько граммов N₂ останется в избытке?",
            "Почему неверно утверждение «N₂ останется в избытке»?",
            "Как по количеству N₂ узнать, сколько H₂ останется в избытке?",
        ):
            with self.subTest(question=question):
                before, after = run(task, diagnosis, question)
                self.assertEqual(before, after)
        for question in ("N₂ артық қала ма?", "Қай зат артық қалады: N₂ ме, H₂ ме?", "H₂ қанша грамы артық қалады?"):
            before, after = run(task, "Дұрыс: N₂ жетіспейді.", question, "kk")
            self.assertEqual(before, after)

    def test_only_identifiable_reactants_and_unqualified_diagnoses(self):
        question = "Сколько граммов CO останется в избытке?"
        diagnosis = "CO — лимитирующий реагент."
        for task, diag in (
            ("2Co + O₂ → 2CoO", diagnosis),  # Co is cobalt, CO is carbon monoxide.
            ("2C + O₂ → 2CO", diagnosis),    # CO is the product.
            ("2CO + O₂ ⇌ 2CO₂", diagnosis),
            ("2C + O₂ → 2CO, затем 2CO + O₂ → 2CO₂", diagnosis),
            ("Даны CO и O₂.", diagnosis),
            ("2CO + O₂ → 2CO₂", "Неверно считать, что CO — лимитирующий реагент."),
            ("2CO + O₂ → 2CO₂", "Если CO в недостатке, расчёт ведётся по нему."),
            ("2CO + O₂ → 2CO₂", "CO не лимитирует реакцию."),
        ):
            with self.subTest(task=task, diagnosis=diag):
                before, after = run(task, diag, question)
                self.assertEqual(before, after)
        before, after = run("2CO + O₂ → 2CO₂", diagnosis, question, subject="physics")
        self.assertEqual(before, after)
        correct_excess_question({"subject": "chemistry", "language": "ru"}, None)
