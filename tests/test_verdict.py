import unittest

from app.tutor import clarify_verdict


def row(language="ru", pupil="4", reference="6"):
    return {"language": language, "task": "", "student_answer": pupil, "correct_answer": reference}


class VerdictTests(unittest.TestCase):
    def test_clarifies_ambiguous_action_without_naming_reference(self):
        self.assertEqual(clarify_verdict("Ты сложил длины.", row()), "Ответ неверный: ты сложил длины.")
        self.assertEqual(clarify_verdict("Сен қабырғаларды қостың.", row("kk")),
                         "Жауабың қате: сен қабырғаларды қостың.")

    def test_preserves_specific_error_and_clear_confirmation(self):
        for feedback, data in [("Ты забыл учесть высоту.", row()), ("Дұрыс емес: бағытты тексер.", row("kk")),
                               ("Верно: длины равны.", row(pupil="6"))]:
            self.assertEqual(clarify_verdict(feedback, data), feedback)

    def test_removes_a_direct_contradiction(self):
        self.assertEqual(clarify_verdict("Верно: знаки совпадают.", row()), "В численном ответе есть ошибка.")
        self.assertEqual(clarify_verdict("Жауабың қате: таңбаны тексер.", row("kk", pupil="6")), "Сандық жауабың дұрыс.")

    def test_abstains_for_text_answers(self):
        self.assertEqual(clarify_verdict("Проверь термин.", row(pupil="метан", reference="этан")), "Проверь термин.")
