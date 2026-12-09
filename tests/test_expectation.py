import unittest

from app.expectation import feedback


def ask(task, gold, student, lang="ru"):
    return feedback(dict(language=lang, subject="math", task=task,
                         student_answer=student, correct_answer=gold))


class ExpectationTests(unittest.TestCase):
    def test_unsorted_pairs_and_percentages(self):
        task = "P(X=6)=1/4, P(X=−2)=50% и P(X=4)=q. Найдите M(X)."
        answer = ask(task, "1,5", "2,5")
        self.assertIn("неполной", answer["diagnosis"])
        self.assertEqual(len(answer["hint_steps"]), 3)
        self.assertFalse(any("1,5" in str(v) for v in answer.values()))
        self.assertTrue(ask(task, "1.5", "3/2")["diagnosis"].startswith("Верно"))

    def test_residual_at_start_and_mixed_signed_values(self):
        task = ("X принимает значения 4; −3 и 1 с вероятностями p; 1/3 и 50% соответственно. "
                "Вычисли математическое ожидание X.")
        self.assertTrue(ask(task, "1/6", "1/6")["diagnosis"].startswith("Верно"))

    def test_kazakh_explicit_complete(self):
        task = "X-тің мәндері: 10; −2; 4. Олардың ықтималдықтары: 10%; 25%; 65%. M(X) мәнін тап."
        answer = ask(task, "3,1", "4", "kk")
        self.assertIn("арифметикалық", answer["diagnosis"])
        self.assertEqual(len(answer["hint_steps"]), 2)
        self.assertIn("орташа", answer["check_question"])

    def test_two_column_description(self):
        task = "Значения X: 12, 3, −4; вероятности: 0,2; 0,7; 0,1. Чему равно математическое ожидание?"
        self.assertIsNotNone(ask(task, "4,1", "15"))

    def test_probabilities_directly_attached_to_values(self):
        task = ("Случайная величина Y равна −4 с вероятностью 25%, а 8 с вероятностью 75%. "
                "Найдите E[Y].")
        self.assertTrue(ask(task, "5", "5")["diagnosis"].startswith("Верно"))
        self.assertIsNone(ask(task.replace("E[Y]", "E[X]"), "5", "5"))

    def test_separate_kazakh_sentences(self):
        task = ("Z кездейсоқ шамасы 3; 8; −4 мәндерін қабылдайды. "
                "Олардың ықтималдықтары сәйкесінше 0,5; 25%; 1/4. Математикалық күтімін табыңыз.")
        self.assertTrue(ask(task, "2,5", "2,5", "kk")["diagnosis"].startswith("Дұрыс"))

    def test_rounding(self):
        task = "P(X=0)=2/3; P(X=1)=1/3. Найдите E[X]."
        self.assertIsNone(ask(task, "0,33", "0"))
        answer = ask(task + " Округлите ответ до сотых.", "0,33", "1/2")
        self.assertIn("усреднении", answer["diagnosis"])

    def test_unknown_or_competing_explanations(self):
        task = "P(X=0)=0,25; P(X=4)=0,75. Найдите M(X)."
        # Пустой остаток после пропуска ненулевого слагаемого даёт ноль.
        self.assertIn("неполной", ask(task, "3", "0")["diagnosis"])
        for observed in ("17", "200"):
            self.assertIn("Сверь", ask(task, "3", observed)["diagnosis"])
        # Две разные ошибки дают один результат: пропуск третьего вклада
        # и повторное деление ожидания на число исходов.
        task = "P(X=6)=1/4, P(X=−2)=50% и P(X=4)=q. Найдите M(X)."
        self.assertIn("Сверь", ask(task, "1,5", "0,5")["diagnosis"])

    def test_abstention(self):
        valid = "P(X=2)=1/2; P(X=4)=1/2. Найдите M(X)."
        for task, gold in [
            (valid, "2"),
            (valid.replace("1/2", "60%"), "3"),
            (valid.replace("1/2", "20%"), "3"),
            (valid.replace("1/2", "q"), "3"),
            (valid.replace("X=4", "X=2"), "2"),
            (valid.replace("X=4", "Y=4"), "3"),
            (valid.replace("M(X)", "M(X²)"), "3"),
            (valid.replace("M(X)", "M(X) при условии X>0"), "3"),
            (valid.replace("Найдите", "Не найдите"), "3"),
            (valid + " Вычтите плату за билет.", "3"),
            (valid.replace("1/2", "5/0"), "3"),
            (valid.replace("1/2", "-0,5"), "3"),
            ("X принимает значения 7; 9; 13 с вероятностями 0,4; 0,6. Найдите M(X).", "9"),
        ]:
            with self.subTest(task=task):
                self.assertIsNone(ask(task, gold, "5"))
