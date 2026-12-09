import unittest

from app.conversions import checked_conversion
from app.tutor import sanitize, TutorAnswer


class ConversionTests(unittest.TestCase):
    def test_clear_false_equality(self):
        for lang in ("ru", "kk"):
            for hint in ("Переведи глубину: 24 бита = 24 байта.", "Байтқа айналдыр: 40 бит = 80 байт",
                         "9 байтов = 16 бит", "8 минут = 30 секунд", "2 км = 2 м", "20 м/с = 20 км/ч"):
                with self.subTest(lang=lang, hint=hint):
                    result = checked_conversion(hint, lang)
                    self.assertNotEqual(result, hint)
                    self.assertNotRegex(result, r"\d")

    def test_leave_true_and_uncertain_statements_intact(self):
        for hint in ("1 с = 1000 мс", "1 м = 100 см", "1,5 часа = 90 минут",
                     "36 км/ч = 10 м/с", "8 бит = 1 байт", "1 Кбайт = 1024 байт",
                     "1 Кбайт = 1000 байт", "1 KiB = 1024 байта", "1 Мм = 1000 км",
                     "16 бит = 8 байт?", "Проверь: 16 бит = 8 байт.", "Неверно: 16 бит = 8 байт.",
                     "Тексер: 16 бит = 8 байт.", "Қате теңдік: 16 бит = 8 байт.",
                     "Он утверждает: 16 бит = 8 байт", "Предположение: 16 бит = 8 байт",
                     "Жорамал: 16 бит = 8 байт", "Баламның жауабы: 16 бит = 8 байт",
                     "Найди ошибку: 16 бит = 8 байт", "Баламның жауабын тап: 16 бит = 8 байт",
                     "Приблизительно: 9 бит = 2 байта", "x + 16 бит = 8 байт",
                     "8 бит = 2·4 байт", "16 бит ≈ 8 байт", "1 м = 3 с", "10 км/ч = 3 м/с"):
            with self.subTest(hint=hint):
                self.assertEqual(checked_conversion(hint, "ru"), hint)

    def test_area_volume_and_scientific_notation(self):
        for hint in ("Переведи объём в кубические метры: 200 см³ = 2·10⁻⁷ м³",
                     "15 см² = 0,15 м²", "40 мм^3 = 4E-6 м3", "3 л = 30000 мл"):
            for language in ("ru", "kk"):
                with self.subTest(hint=hint, language=language):
                    self.assertNotEqual(checked_conversion(hint, language), hint)
        for hint in ("200 см³ = 2·10⁻⁴ м³", "5 мл = 5 см³",
                     "1,5 дм² = 150 см²", "1 мм3 = 1е−9 м^3", "3 м = 300 см²",
                     "Проверь: 2 м³ = 2 см³.", "2·10⁻⁴ м³ = (2/100)³ см³"):
            with self.subTest(hint=hint):
                self.assertEqual(checked_conversion(hint, "ru"), hint)

    def test_scope_does_not_rewrite_diagnosis_or_question(self):
        row = {"language": "ru", "task": "Сравни записи.", "student_answer": "2", "correct_answer": "64"}
        before = TutorAnswer("Ты записал ложное равенство: 16 бит = 8 байт.",
                             ["16 бит = 8 байт", "Перечитай условие."], "Почему 16 бит = 8 байт?")
        after = sanitize(before, row)
        self.assertEqual(after.diagnosis, before.diagnosis)
        self.assertEqual(after.check_question, before.check_question)
        self.assertEqual(after.hint_steps[1], before.hint_steps[1])
        self.assertNotIn("16 бит = 8 байт", after.hint_steps[0])
