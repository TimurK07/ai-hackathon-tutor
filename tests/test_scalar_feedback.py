import copy
import unittest

from app.scalar_feedback import compare_answers, correct_scalar_feedback
from app.tutor import TutorAnswer


def row(task, correct, pupil, language="ru", subject="physics"):
    return dict(task=task, correct_answer=correct, student_answer=pupil, language=language, subject=subject)


def answer(diagnosis, hints=None):
    return TutorAnswer(diagnosis, hints or ["Подпиши исходные единицы.", "Проверь вычисление."], "Как это проверить?")


class ScalarComparisonTests(unittest.TestCase):
    def test_scales_and_exact_arithmetic(self):
        for gold, pupil, equality in [
            ("1/8 кг", "125 граммов", True), ("−1,8·10⁻³ км", "−180 см", True),
            ("90 км/сағ", "25 м/с", True), ("1/4 м", "2,6e1 см", False),
            ("3 секунды", "3 метра", False), ("2 м²", "20000 см²", True),
            ("1 дм^3", "1 л", True), ("6,02E-3 моль", "6,02 ммоль", True), ("0,4", "4/10", True),
            ("3 секунды", "3% раствор", None), ("2/0", "2", None),
            ("8 кбайт", "8192 байта", None), ("5–7", "6", None),
        ]:
            with self.subTest(gold=gold, pupil=pupil):
                self.assertIs(compare_answers(row("", gold, pupil)), equality)

    def test_unspecified_unit_requires_a_stated_output_unit(self):
        for task, gold, pupil, expected in [
            ("Какова вероятность? Дайте ответ десятичной дробью.", "1/2", "50%", True),
            ("Ықтималдығы қандай? Ондық бөлшекпен жазыңыз.", "1/4", "25 пайыз", True),
            ("Какова вероятность в процентах?", "25", "25%", True),
            ("Длину дайте в метрах. Ответ в метрах.", "0,35", "35 см", True),
            ("Ұзындығы неше сантиметр?", "50", "0,5 м", True),
            ("Найдите путь.", "35", "35 см", None),
            ("Вычислите длину в метрах или в сантиметрах.", "35", "35 см", None),
            ("Найдите время в секундах.", "12", "12", True),
        ]:
            with self.subTest(task=task):
                self.assertIs(compare_answers(row(task, gold, pupil)), expected)

    def test_rounding_needs_an_explicit_precision(self):
        for task, gold, pupil, expected in [
            ("Округлите до сотых.", "1/7", "0,14", True),
            ("Мыңдық үлеске дейін дөңгелектеңіз.", "−5/8", "−0,625", True),
            ("Дайте ответ с точностью до сотых.", "−1,235", "−1,24", True),
            ("Округлите до сотых.", "1,235", "1,23", False),
            ("Запишите точное значение.", "1/7", "0,14", False),
        ]:
            with self.subTest(task=task):
                self.assertIs(compare_answers(row(task, gold, pupil)), expected)


    def test_absolute_tolerance_must_apply_to_final_answer(self):
        for task, pupil, expected in [
            ("Допустимая абсолютная погрешность ответа не более 0,005.", "0,295", True),
            ("Жауаптың абсолюттік қателігі 0,005-тен аспауы керек.", "0,305", True),
            ("Допустимая абсолютная погрешность ответа не более 0,005.", "0,30501", False),
            ("Погрешность измерения диаметра не более 0,1.", "0,305", False),
            ("Допустимая абсолютная погрешность ответа не более 0,1 процента.", "0,305", False),
        ]:
            with self.subTest(task=task):
                self.assertIs(compare_answers(row(task, "0,3", pupil)), expected)


class ClaimVerificationTests(unittest.TestCase):
    def test_reversed_quotient_recognizes_new_frequency_and_speed(self):
        for lang, task, claim in [
            ("ru", "Скорость волны 18 м/с, частота 24 Гц. Какова длина волны в метрах?", "Ты сложил частоту и скорость."),
            ("kk", "Толқынның жиілігі 24 Гц, таралу жылдамдығы 18 м/с. Толқын ұзындығы неше метр?", "Сен екі шаманы қостың."),
        ]:
            with self.subTest(lang=lang):
                feedback = answer(claim)
                original = copy.deepcopy(feedback)
                correct_scalar_feedback(row(task, "3/4", "4/3", lang), feedback)
                self.assertNotEqual(feedback.diagnosis, original.diagnosis)
                self.assertEqual(feedback.hint_steps, original.hint_steps)
                self.assertEqual(feedback.check_question, original.check_question)

    def test_dimensionally_invalid_sum_preserves_comparison_questions(self):
        task = "По тросу идёт волна с частотой 4 Гц и скоростью 20 м/с. Какова длина волны в метрах?"
        draft = answer("Верно.", ["Сложи 1/v и 1/f", "Можно ли сложить 1/v и 1/f?"])
        correct_scalar_feedback(row(task, "5", "5"), draft)
        self.assertIn("Раздели скорость", draft.hint_steps[0])
        self.assertEqual(draft.hint_steps[1], "Можно ли сложить 1/v и 1/f?")

    def test_mass_scale_and_reordered_data(self):
        task = "Молярная масса вещества 65 г/моль, масса образца 130 миллиграммов. Найдите количество вещества в молях."
        draft = answer("Ты разделил массу образца на молярную массу.")
        correct_scalar_feedback(row(task, "0,002", "2", subject="chemistry"), draft)
        self.assertIn("без перевода", draft.diagnosis)
        # When both quantities use kilograms, dividing the displayed numbers works.
        good = row(task.replace("г/моль", "кг/моль").replace("миллиграммов", "кг"),
                   "2", "2000", subject="chemistry")
        unchanged = answer("Ты разделил массу на молярную массу.")
        original = copy.deepcopy(unchanged)
        correct_scalar_feedback(good, unchanged)
        self.assertEqual(unchanged, original)

    def test_formula_equivalence_and_dimensional_claim(self):
        ru = row("Лампа работала 3 мин при мощности 10 Вт. Какую энергию она потребила в джоулях?", "1800", "1,8 кДж")
        draft = answer("Верно. E = P/t.", ["Запиши P = E/t.", "E = P·t·t"])
        correct_scalar_feedback(ru, draft)
        self.assertIn("E = P·t.", draft.diagnosis)
        self.assertEqual(draft.hint_steps[0], "Запиши P = E/t.")
        self.assertNotEqual(draft.hint_steps[1], "E = P·t·t")
        kk = row("Шам 2 минут тұрақты 75 Вт қуат тұтынды. Энергияны килоджоульмен есептеңіз.", "9", "9", "kk")
        draft = answer("Дұрыс. E = t·P.", ["Ватт метрге сәйкес", "E = P·t"])
        correct_scalar_feedback(kk, draft)
        self.assertEqual(draft.diagnosis, "Дұрыс. E = t·P.")
        self.assertNotIn("метрге сәйкес", draft.hint_steps[0])
        self.assertEqual(draft.hint_steps[1], "E = P·t")

    def test_quoted_hypothetical_and_mismatched_reference(self):
        task = "Мотор работал 20 с с постоянной мощностью 9 Вт. Сколько джоулей составила работа?"
        control = answer("Верно: E = P·t.", ["Почему не E = P/t?", "В задаче ученику дали утверждение «E = P/t»."])
        original = copy.deepcopy(control)
        correct_scalar_feedback(row(task, "180", "180"), control)
        self.assertEqual(control, original)
        for changed, gold, pupil in [
            (task, "190", "190"), (task.replace("20 с", "20 с или 30 с"), "180", "180"),
            (task.replace("постоянной", "переменной"), "180", "180"), (task, "180", "18 метров"),
        ]:
            bad = answer("Верно: E = P/t.")
            original = copy.deepcopy(bad)
            correct_scalar_feedback(row(changed, gold, pupil), bad)
            self.assertEqual(bad, original)

    def test_unrecognized_student_error_and_correct_explanation_are_untouched(self):
        task = "Волна движется со скоростью 18 м/с при частоте 24 Гц. Найдите длину волны в метрах."
        for pupil, diagnosis in [("22", "Ты сложил величины."), ("4/3", "Ты разделил величины в обратном порядке.")]:
            draft = answer(diagnosis)
            original = copy.deepcopy(draft)
            correct_scalar_feedback(row(task, "0,75", pupil), draft)
            self.assertEqual(draft, original)
