import unittest

from app.leak import reveals_result

TASK = "Найдите, при каком x выражение (x − 3)² + 7 принимает наименьшее значение."


class AssignedAnswerTest(unittest.TestCase):
    def test_assignment_names_answer_present_in_task(self):
        self.assertTrue(reveals_result("Ең аз мәні x = 3 болғанда шығады", "3", TASK))
        self.assertTrue(reveals_result("Подставь x = 3 в выражение", "3", TASK))

    def test_value_given_by_the_task_is_not_a_leak(self):
        self.assertFalse(reveals_result("Подставь x = 3", "3", "Найдите f(x) при x = 3."))
        self.assertFalse(reveals_result("Сократи дробь и подставь x = −1", "−1", "lim (x→−1) (x² + 4x + 3)/(x² − 1)"))
        self.assertFalse(reveals_result("При q = 128 условие ложно", "128", "while q < 128:\n    q = q * 2"))

    def test_expressions_and_other_numbers_are_not_answers(self):
        self.assertFalse(reveals_result("Получилось x = −4 + 3y", "−4", "x + 3y = −4"))
        self.assertFalse(reveals_result("Сила тяжести m·g = 5·10 Н", "5", "Масса груза 5 кг"))
        self.assertFalse(reveals_result("Возьми x = 30", "3", TASK))


if __name__ == "__main__":
    unittest.main()
