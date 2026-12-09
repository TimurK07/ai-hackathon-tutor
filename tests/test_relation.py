import unittest

import app.relation as relation
from app.tutor import TutorAnswer, sanitize, user_message

ROW = {"subject": "physics", "language": "ru", "task": "Найдите объём файла. Ответ в Кбайтах.",
       "correct_answer": "2500", "student_answer": "1250"}


class RelationTest(unittest.TestCase):
    def test_relations(self):
        cases = {
            ("2500", "1250"): "ответ ученика ровно в 2 раза меньше верного",
            ("4032", "−4032"): "ответ ученика отличается от верного только знаком",
            ("7,62", "221,05"): "ответ ученика ровно в 29 раз больше верного",
            ("0,25", "250"): "ответ ученика ровно в 1000 раз больше верного",
            ("10", "36"): "ответ ученика ровно в 3,6 раза больше верного",
            ("2047", "2048"): "ответ ученика на 1 больше верного",
            ("16384", "16382"): "ответ ученика на 2 меньше верного",
            ("58,67", "58,66"): "ответ ученика очень близок к верному, но не совпадает с ним",
            ("14,4", "562,5"): "ответ ученика больше верного",
            ("0,91", "−0,07"): "ответ ученика другого знака, чем верный",
        }
        for (correct, student), expected in cases.items():
            self.assertEqual(relation.relation(correct, student), expected, (correct, student))

    def test_no_relation(self):
        for correct, student in [("58,67", "58,7"), ("101101", "1011"), ("125/6", "12"),
                                 ("e; r", "e"), ("+5", "5"), ("5 м", "500 см")]:
            self.assertIsNone(relation.relation(correct, student), (correct, student))

    def test_prompt_line_follows_flag(self):
        old = relation.ENABLED
        try:
            relation.ENABLED = False
            self.assertNotIn("Сравнение ответов", user_message(ROW))
            relation.ENABLED = True
            self.assertTrue(user_message(ROW).endswith(
                "Ответ ученика неверный.\nСравнение ответов: ответ ученика ровно в 2 раза меньше верного."))
            self.assertNotIn("Сравнение ответов", user_message({**ROW, "student_answer": "2500"}))
        finally:
            relation.ENABLED = old

    def test_retold_relation_is_dropped(self):
        ans = TutorAnswer("Ты забыл про второй канал: твой ответ в 2 раза меньше верного ответа.",
                          ["Сколько каналов в стерео?", "Умножь на число каналов."],
                          "Сколько каналов у стереозаписи?")
        out = sanitize(ans, ROW)
        self.assertNotIn("верного ответа", out.diagnosis)
        kk = {**ROW, "language": "kk"}
        self.assertTrue(relation.mentions_relation("Сенің жауабың дұрыс жауаптан 2 есе кіші."))
        self.assertFalse(relation.mentions_relation("Радиус диаметрден екі есе кіші."))
        for leaky in ["Твой ответ в 1000 раз больше: ты не перевёл граммы в килограммы.",
                      "Раздели свой ответ на 8, чтобы получить байты.",
                      "Твой ответ отличается только знаком.",
                      "Ответ получился на 1 больше, чем нужно.",
                      "Жауабыңды 8-ге бөл.", "Сенің жауабың 2 есе кіші.",
                      "Жауабың тек таңбасымен ерекшеленеді."]:
            self.assertTrue(relation.mentions_relation(leaky), leaky)
        for fine in ["Сила тяжести в 2 раза больше на этой планете.", "Подставь x = 6: получается ли верное числовое неравенство?",
                     "Переведи 77 °C в кельвины: прибавь 273.", "Жылдамдықты 3,6-ға бөл."]:
            self.assertFalse(relation.mentions_relation(fine), fine)
        self.assertIsNotNone(sanitize(TutorAnswer("Сен арналар санын ескермедің.", ["Стерео — екі арна.", "Арналар санына көбейт."],
                                                  "Стереода неше арна бар?"), kk))


if __name__ == "__main__":
    unittest.main()
