import unittest
from copy import deepcopy

from app.derivative import correct_derivative
from app.tutor import TutorAnswer


def row(task, gold="54", student="18", language="ru"):
    return dict(task=task, correct_answer=gold, student_answer=student, language=language, subject="math")


def misleading():
    return TutorAnswer("Ты потерял множитель 2.", ["Формула скорости: v = A·cos(t)"], "Почему v = sin(t)?")


class DerivativeTests(unittest.TestCase):
    def test_missing_inner_slope_and_decimal_point(self):
        case = row("Вычислите G′(0,5), если G(y) = (3·y + 7,5)^2.")
        result = misleading()
        correct_derivative(case, result)
        self.assertIn("внешней степени", result.diagnosis)
        self.assertEqual(len(result.hint_steps), 3)
        self.assertNotRegex(result.text(), r"\d|cos|sin")

    def test_independent_wordings(self):
        cases = [
            row("Высота платформы описана функцией h(t) = (3t + 2)². Найдите h′(2).", "48", "16"),
            row("Для функции g(w)=(4w+1)^3 вычислите g′(1).", "300", "75"),
            row("Путь задан законом H(r)=(5r+1)². Определите производную в точке r=0,5.", "35", "7"),
            row("Q(w)=(4w+1)³ функциясының w=1 нүктесіндегі туындысын табыңыз.", "300", "75", "kk"),
        ]
        for case in cases:
            with self.subTest(task=case["task"]):
                result = misleading()
                correct_derivative(case, result)
                self.assertNotIn("sin", result.text())
                self.assertNotIn("cos", result.text())

    def test_kazakh_negative_slope_and_superscript(self):
        case = row("Егер H(z) = (−5z + 4)³ болса, H′(0) мәнін табыңыз.", "-240", "48", "kk")
        result = TutorAnswer("Сен 7 көбейткішін ұмытып кеттің.", ["Туынды = sin(z)"], "Неліктен?")
        correct_derivative(case, result)
        self.assertIn("жақша", result.diagnosis.lower())
        self.assertNotIn("sin", result.text())
        self.assertEqual(result.check_question, "Неліктен?")

    def test_correct_student_and_correct_model_fields(self):
        case = row("Найди f′(0), если f(t)=(3t+9)^2.", student="54")
        answer = misleading()
        correct_derivative(case, answer)
        self.assertIn("Верно", answer.diagnosis)
        good = TutorAnswer("Ты не пропустил множитель 3.",
                           ["Возьми производную степени.", "Например: v = cos(t) для другой функции.",
                            "Не используй формулу v = sin(t) для степени."],
                           "Как найти производную sin(t)?")
        before = deepcopy(good)
        correct_derivative(case, good)
        self.assertEqual(good, before)

    def test_numerical_and_grammatical_abstention(self):
        cases = [
            row("Найди f′(0), если f(t)=(3t+9)^2.", gold="53"),
            row("Найди f′(0), если f(t)=(3t+9)^2.", student="17"),
            row("Найди f′(0), если f(t)=(3t+9)^2.", student="18 м"),
            row("Найди f′′(0), если f(t)=(3t+9)^2."),
            row("Найди f′(0), если f(t)=(3t+9)^2 + t^2."),
            row("Найди f′(0), если f(t)=(3x+9)^2."),
            row("Найди g′(0), если f(t)=(3t+9)^2."),
            row("Найди f′(0), если f(t)=(3t+9)^3.", gold="729", student="243"),
            row("Найди f′(0), если f(t)=(3t+2)^2.", gold="12", student="4"),
            row("Если сигнал G(t)=(3t+9)^2, найди отношение скорости и ускорения при t=0."),
            row("Ученик ошибочно записал f(t)=(3t+9)^2. Найди f′(0)."),
            row("Даны f(t)=(3t+9)^2, g(t)=t. Найди f′(0)."),
        ]
        for case in cases:
            with self.subTest(task=case["task"], student=case["student_answer"]):
                answer = misleading()
                correct_derivative(case, answer)
                self.assertEqual(answer, misleading())
