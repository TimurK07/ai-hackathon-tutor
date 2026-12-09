import unittest

from app.leak import reveals_result
from app.momentum import feedback


def row(task, gold, pupil, language="ru"):
    return {"task": task, "correct_answer": str(gold), "student_answer": str(pupil),
            "subject": "physics", "language": language}


RU = ("Вагон массой 5 кг движется вправо со скоростью 6 м/с, а вагон массой 3 кг "
      "едет влево со скоростью 2 м/с. После удара вагоны сцепились. Определите общую скорость.")
KK = ("Массасы 5 кг арба оңға қарай 6 м/с жылдамдықпен қозғалады, ал массасы 3 кг "
      "арба солға қарай 2 м/с жылдамдықпен қозғалады. Арбалар соқтығысып, тіркесіп кетті. "
      "Ортақ жылдамдықты тап.")
REST = ("Со скоростью 8 м/с движется платформа массой 3 кг. Она врезается в неподвижную "
        "платформу массой 5 кг, и платформы сцепляются. Найдите их общую скорость.")


class MomentumTest(unittest.TestCase):
    def check(self, data, phrase):
        answer = feedback(data)
        self.assertIsNotNone(answer)
        self.assertIn(phrase, answer["diagnosis"])
        self.assertEqual(len(answer["hint_steps"]), 3)
        self.assertTrue(answer["check_question"].endswith("?"))
        text = " ".join([answer["diagnosis"], *answer["hint_steps"], answer["check_question"]])
        self.assertFalse(reveals_result(text, data["correct_answer"], data["task"]))

    def test_countermoving_both_languages(self):
        for task, language, phrases in (
            (RU, "ru", ("Верно.", "знак", "простым средним", "массу лишь одного")),
            (KK, "kk", ("Дұрыс.", "таңбасын", "арифметикалық ортасына", "бір дененің массасына")),
        ):
            for pupil, phrase in zip(("3,375 м/с", "4,125", "2,5", "5.4"), phrases):
                with self.subTest(language=language, pupil=pupil):
                    self.check(row(task.replace("2 м/с", "1 м/с"), "3,375", pupil, language), phrase)

    def test_rest_and_rounded_energy(self):
        self.check(row(REST, 3, "4.8"), "покоилось")
        task = REST + " Ответ округлите до сотых."
        self.check(row(task, 3, "4,90"), "кинетической энергии")
        self.assertIsNone(feedback(row(REST, 3, "4,90")))

    def test_requested_rounding_on_half_and_zero_result(self):
        task = REST.replace("8 м/с", "5 м/с").replace("3 кг", "1 кг").replace("5 кг", "7 кг") + " Ответ округлите до сотых."
        self.check(row(task, "0,63", "0,63"), "Верно.")
        self.assertIsNone(feedback(row(task, "0,62", "0,62")))
        balanced = RU.replace("6 м/с", "3 м/с").replace("2 м/с", "5 м/с")
        self.check(row(balanced, "0", "0"), "Верно.")

    def test_moving_body_second(self):
        task = ("Бірінші арба тыныш тұрғанда оның массасы 2 кг еді, ал массасы 7 кг "
                "екінші арба 9 м/с жылдамдықпен келіп, онымен іліністі. Ортақ жылдамдықты тап.")
        self.check(row(task, 7, "31,5", "kk"), "тыныш тұрған дененің массасына")

    def test_relative_direction_and_absolute_speed(self):
        task = RU.replace("вправо ", "").replace("влево", "навстречу ему")
        self.check(row(task, 3, "4.5"), "знак")
        reversed_axes = RU.replace("вправо", "налево").replace("влево", "вправо").replace("налево", "влево")
        self.check(row(reversed_axes, 3, "4.5"), "знак")
        together = RU.replace("влево", "вправо")
        self.check(row(together, 4.5, 3), "знак")
        ordered = ("Два вагона массами 5 кг и 3 кг двигались навстречу друг другу со скоростями "
                   "6 м/с и 2 м/с соответственно. После столкновения они сцепились. Какова общая скорость?")
        self.check(row(ordered, 3, 4.5), "знак")

    def test_signed_projections_when_both_speeds_explicit(self):
        task = (RU.replace("вправо ", "").replace("влево ", "").replace(" 6 м/с", " -6 м/с")
                .replace(" 2 м/с", " +2 м/с").replace("общую скорость", "проекцию общей скорости"))
        self.check(row(task, "-3", "-2"), "простым средним")
        self.assertIsNone(feedback(row(task, 3, 3)))

    def test_ambiguous_or_unmatched_error_and_bad_gold(self):
        ambiguous = REST.replace("8 м/с", "6 м/с").replace("3 кг", "2 кг").replace("5 кг", "6 кг")
        # Energy and the unweighted average both predict the same pupil answer.
        for item in (row(ambiguous, "1,5", 3), row(REST, 3, 100), row(REST, 3, 8), row(RU, 3, 2), row(REST, 7, "4,8"),
                     row(REST, "3 см/с", 3), row(RU, 3, "4.5 кг")):
            with self.subTest(item=item):
                self.assertIsNone(feedback(item))

    def test_ambiguous_binding_and_incompatible_requests(self):
        neither_direction = RU.replace("вправо ", "").replace("влево ", "")
        bad_tasks = (
            neither_direction,
            RU.replace("сцепились", "разлетелись"),
            RU.replace("сцепились", "не сцепились"),
            RU.replace("общую скорость", "потерю кинетической энергии"),
            RU.replace("общую скорость", "скорость до удара"),
            RU.replace("общую скорость", "общую скорость и кинетическую энергию"),
            RU.replace("общую скорость", "проекцию общей скорости"),
            RU.replace("3 кг", "3000 г"),
            RU.replace("влево", "под углом"),
            RU.replace("После удара", "Со стороны действует внешняя сила. После удара"),
            RU + " Третий вагон массой 9 кг покоится.",
            RU + " После удара скорость равна 3 м/с.",
            "Вагоны имели массы 5 кг и 3 кг. Их скорости составляли 2 м/с и 6 м/с. "
            "Они двигались навстречу и сцепились. Найдите их общую скорость.",
        )
        for task in bad_tasks:
            with self.subTest(task=task):
                self.assertIsNone(feedback(row(task, 3, "4.5")))
        self.assertIsNone(feedback(dict(row(RU, 3, 3), subject="math")))
        self.assertIsNone(feedback(dict(row(RU, 3, 3), language="en")))


if __name__ == "__main__":
    unittest.main()
