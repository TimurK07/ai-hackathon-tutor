import unittest

from app.media_size import feedback


def row(task, gold, student, lang="ru"):
    return dict(subject="informatics", language=lang, task=task,
                correct_answer=str(gold), student_answer=str(student))


SOUND = "Стереозвук PCM, частота 11 кГц, глубина 16 бит, длительность 3 с. Каков размер записи в байтах?"
RASTER = "Несжатое растровое изображение 32×64 пикселей, глубина цвета 24 бита. Каков объём в байтах?"
PREFIX = "Моно PCM: 8 192 Гц, 16 бит, 5 секунд. Каков размер в Кбайтах?"


class MediaSizeTest(unittest.TestCase):
    def check_feedback(self, sample, phrase):
        result = feedback(sample)
        self.assertIsInstance(result, dict)
        self.assertEqual(set(result), {"diagnosis", "hint_steps", "check_question"})
        self.assertIn(phrase, result["diagnosis"])
        self.assertEqual(len(result["hint_steps"]), 3)
        self.assertTrue(result["check_question"].endswith("?"))
        return result

    def test_pcm_error_signatures(self):
        for student, phrase in [(66000, "одного канала"), (132, "килогерцы"),
                                (1056000, "битами и байтами"), (132001, "расходится"),
                                ("132 000 байтов", "Верно")]:
            with self.subTest(student=student):
                self.check_feedback(row(SOUND, 132000, student), phrase)

    def test_channels_and_units_kazakh(self):
        task = ("Сығылмаған дыбыс жазбасы: бір арна, 7 кГц, 24 бит, 2 минут. "
                "Жазбаның көлемін байтпен өрнекте.")
        self.check_feedback(row(task, 2520000, 42000, "kk"), "минутты секунд")

    def test_ambiguous_error_is_not_labeled(self):
        task = SOUND.replace("Стереозвук", "8 каналов, звук").replace("в байтах", "в битах")
        self.check_feedback(row(task, 4224000, 528000), "расходится")

    def test_prefixes_require_definitions(self):
        self.assertIsNone(feedback(row(PREFIX, 80, 81.92)))
        self.check_feedback(row(PREFIX + " 1 Кбайт = 1024 байта.", 80, "81,92"), "приставки")
        self.check_feedback(row(PREFIX + " 1 Кбайт = 1000 байт.", "81,92", "80"), "приставки")
        self.check_feedback(row(PREFIX.replace("Кбайтах", "KiB"), 80, 80), "Верно")
        self.assertIsNone(feedback(row(PREFIX + " 1 Кбайт = 1024 байта. 1 Кбайт = 1000 байт.", 80, 80)))
        self.assertIsNone(feedback(row(PREFIX.replace("Кбайтах", "Kib"), 80, 80)))

    def test_reverse_order_prefix_definitions(self):
        task = "Переведи 2 МБ в байты. 1 МБ = 1024 КБ. 1 КБ = 1024 байта."
        self.check_feedback(row(task, 2097152, 2097152), "Верно")
        self.check_feedback(row(task, 2097152, 2000000), "приставки")

    def test_simple_bit_byte_conversions(self):
        cases = [("Сколько байтов в 312 битах?", 39, 312, "ru", "битами и байтами"),
                 ("Сколько байтов в 312 битах?", 39, 2496, "ru", "умножать"),
                 ("Вырази 39 байтов в битах.", 312, 39, "ru", "битами и байтами"),
                 ("312 битті байтқа айналдыр.", 39, 312, "kk", "бит пен байт"),
                 ("39 байт — неше бит?", 312, 312, "kk", "Дұрыс"),
                 ("Переведи 1,5 KiB в байты.", 1536, 1536, "ru", "Верно")]
        for task, gold, student, lang, word in cases:
            with self.subTest(task=task):
                self.check_feedback(row(task, gold, student, lang), word)

    def test_raster_bits_per_pixel(self):
        self.check_feedback(row(RASTER, 6144, 256), "один бит")
        task = "Сығылмаған растрлық кескін 64×24 пиксель, түс тереңдігі 4 бит. Көлемі неше байт?"
        self.check_feedback(row(task, 768, 6144, "kk"), "бит пен байт")

    def test_palette_requires_minimal_fixed_bit_count(self):
        task = ("Несжатый растр 48×24 пикселя. Для каждого пикселя отводится минимальное число бит "
                "для палитры из 23 цветов. Каков объём в байтах?")
        result = self.check_feedback(row(task, 720, 3312), "число цветов")
        self.assertIn("двоичного кода", result["hint_steps"][1])
        self.assertIsNone(feedback(row(task.replace("минимальное ", ""), 720, 3312)))
        self.assertIsNone(feedback(row(task.replace("48×24", "47×24"), 705, 3312)))

    def test_abstains_on_unverified_or_compound_tasks(self):
        variants = [(SOUND.replace("Стереозвук", "Звук"), 66000),
                    (SOUND.replace("Стереозвук", "Звук 3 канала, стерео"), 132000),
                    (SOUND.replace("PCM", "MP3"), 132000),
                    (SOUND.replace("PCM", "не PCM"), 132000),
                    (SOUND.replace("PCM", "PCM после сжатия"), 132000),
                    (SOUND.replace("11 кГц", "11 кГц или 22 кГц"), 132000),
                    (SOUND.replace("3 с", "1 час 3 с"), 132000),
                    (SOUND.replace("11 кГц", "-11 кГц"), 132000),
                    (SOUND.replace("3 с", "3 с и ещё 4 с"), 132000),
                    (SOUND.replace("16 бит", "16 бит на оба канала"), 132000),
                    (SOUND.replace("16 бит", "12 бит"), 99000),
                    (SOUND.replace("3 с", "0,00001 с"), "0,44"),
                    (SOUND + " Сколько секунд можно хранить?", 132000),
                    (SOUND.replace("байтах", "байтах и битах"), 132000),
                    (RASTER.replace("Несжатое", "Сжатое"), 6144),
                    (RASTER.replace("24 бита", "24 бита на канал"), 6144),
                    (RASTER.replace("изображение", "изображение с заголовком"), 6144),
                    ("Файл содержит 32 бита. Сколько байтов занимает половина файла?", 4),
                    ("Переведи 26 кбит в байты.", 3250),
                    ("Время передачи 256 байт. Скорость 8 бит/с. Сколько секунд?", 256)]
        for task, gold in variants:
            with self.subTest(task=task):
                self.assertIsNone(feedback(row(task, gold, gold)))

    def test_generated_pcm_parameters(self):
        for frequency in (147, 1250):
            for seconds in (7, 21):
                for depth in (8, 24):
                    for channels in (1, 3):
                        task = (f"Звук без сжатия: {frequency} Гц, {seconds} с, {depth} бит, "
                                f"{channels} канала. Объём записи в байтах?")
                        gold = frequency * seconds * depth * channels // 8
                        with self.subTest(task=task):
                            self.check_feedback(row(task, gold, gold), "Верно")
                            self.assertIsNone(feedback(row(task, gold + 1, gold)))

    def test_gold_and_student_contract(self):
        for sample in [row(SOUND, 1, 132000), row(SOUND, 132000, "132000 бит"),
                       row(SOUND, 132000, "пропуск"), row(SOUND, "132000 бит", "132000"),
                       row(SOUND, 132000, 132000, "en"), {**row(SOUND, 132000, 0), "subject": "physics"},
                       {}]:
            with self.subTest(sample=sample):
                self.assertIsNone(feedback(sample))


if __name__ == "__main__":
    unittest.main()
