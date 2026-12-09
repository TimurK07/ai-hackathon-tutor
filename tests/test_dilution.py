import unittest

from app.dilution import feedback
from app.leak import reveals_result


def case(task, gold, student, lang="ru"):
    return dict(subject="chemistry", language=lang, task=task, correct_answer=gold, student_answer=student)


class DilutionTests(unittest.TestCase):
    def check(self, row, phrase):
        result = feedback(row)
        self.assertIsNotNone(result)
        self.assertIn(phrase, result["diagnosis"])
        text = " ".join([result["diagnosis"], *result["hint_steps"], result["check_question"]])
        self.assertFalse(reveals_result(text, row["correct_answer"], row["task"]))
        self.assertNotRegex(text, r"\d")
        self.assertTrue(result["check_question"].endswith("?"))

    def test_added_water_changes_the_total_volume(self):
        self.check(case("Было 200 мл раствора с концентрацией 1,2 моль/л. Добавили 300 мл воды. "
                        "Чему равна конечная концентрация раствора?", "0,48", "0,8"), "добавленной воды")
        self.check(case("Концентрациясы 0,9 моль/л болатын 100 мл ерітіндіге 200 мл су қосты. "
                        "Ерітіндінің соңғы концентрациясы қандай?", "0,3", "0,45", "kk"), "қосылған судың")

    def test_filling_to_a_mark_in_mixed_units(self):
        task = ("100 мл раствора с концентрацией 120 ммоль/л довели водой до объёма 0,25 л. "
                "Какова конечная концентрация в моль/л?")
        self.check(case(task, "0,048", "80 ммоль/л"), "добавленной воды")
        self.check(case(task, "0,048", "0,048"), "Верно")
        self.check(case("Ерітіндінің бастапқы көлемі 100 мл, концентрациясы 0,9 моль/л. "
                        "Су қосып, көлемін 300 мл-ге дейін жеткізді. Соңғы концентрацияны табыңыз.",
                        "0,3", "0,225", "kk"), "соңғы көлем")

    def test_requested_water_volume(self):
        self.check(case("Сколько литров воды нужно добавить к 36 мл раствора с концентрацией 6 моль/л, "
                        "чтобы получить раствор 1,5 моль/л?", "0,108", "144 мл"), "всего раствора")
        self.check(case("Концентрациясы 500 ммоль/л 150 мл ерітіндіден 0,25 моль/л ерітінді алу үшін "
                        "неше миллилитр су қосу керек?", "150", "300", "kk"), "толық көлеміне")

    def test_monoprotic_acid_with_stated_rounding(self):
        self.check(case("Концентрация HNO₃ в растворе 0,042 моль/л. Раствор разбавили водой в 10 раз. "
                        "Каков pH? Округлите до сотых.", "2,38", "1,38"), "до разбавления")
        self.check(case("HCl концентрациясы 0,02 моль/л. Ерітіндіні сумен 10 есе сұйылтты. "
                        "pH мәнін есептеңіз. Жауабын жүздікке дейін дөңгелектеңіз.", "2,70", "2,7", "kk"), "Дұрыс")

    def test_abstains_on_unverified_or_ambiguous_errors(self):
        base = "100 мл раствора с концентрацией 0,6 моль/л довели водой до 300 мл. Какова концентрация?"
        for row in (
            case(base, "0,1", "0,3"), case(base, "0,2", ""), case(base, "0,2", "0,21"),
            case(base, "0,2", "0,3 г"), case(base.replace("водой", "вторым раствором"), "0,2", "0,3"),
            case(base.replace("300 мл", "200 мл"), "0,3", "0,6"),
            case(base.replace("водой до", "водой почти до"), "0,2", "0,3"),
            case(base.replace("300 мл", "300 мл, затем отлили часть"), "0,2", "0,3"),
            case(base.replace("Какова концентрация?", "Какова концентрация в г/л?"), "0,2", "0,3"),
            case(base.replace("довели", "не довели"), "0,2", "0,3"),
            case("100 мл раствора H₂SO₄ разбавили водой в 10 раз. Найдите pH.", "2", "1"),
            case("Концентрация HF 0,03 моль/л. Раствор разбавили водой в 10 раз. Найдите pH.", "2,52", "1,52"),
            case("Концентрация HCl 0,000001 моль/л. Раствор разбавили водой в 1000 раз. Найдите pH.", "9", "6"),
        ):
            with self.subTest(row=row):
                self.assertIsNone(feedback(row))
