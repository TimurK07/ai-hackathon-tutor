import sys
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from bench.run_bench import make_caller, valid_response
from scripts.proxy_score import says_right


class BenchmarkTests(unittest.TestCase):
    def test_wire_response_is_checked_before_normalization(self):
        answer = {"diagnosis": "Объяснение", "hint_steps": ["Шаг А", "Шаг Б"],
                  "check_question": "Как проверить?"}
        self.assertTrue(valid_response(answer))
        for updates in ({"hint_steps": "Шаг"}, {"hint_steps": ["А"]},
                        {"hint_steps": ["А", 2]}, {"check_question": " "}, {"extra": 1}):
            with self.subTest(updates=updates):
                self.assertFalse(valid_response(answer | updates))
        self.assertFalse(valid_response(None))

    def test_strict_mode_recognizes_a_backend_failure(self):
        response = Mock(headers={"X-Tutor-Backend-Error": "1"})
        response.json.return_value = {"diagnosis": "Описание", "hint_steps": ["А", "Б"],
                                      "check_question": "Как проверить?"}
        payload = dict(id="1", subject="math", language="ru", task="Сумма",
                       correct_answer="4", student_answer="3")
        with patch.dict(sys.modules, {"requests": SimpleNamespace(post=Mock(return_value=response))}):
            with self.assertRaises(RuntimeError):
                make_caller("http://tutor", strict=True)(payload)
            self.assertIsNotNone(make_caller("http://tutor")(payload)[0])

    def test_verdict_describes_the_whole_answer(self):
        for text in ("Дұрыс емес.", "Сен формуланы дұрыс қолдандың, бірақ бірлікті ауыстырмадың.",
                     "Сен бұл көлемді қолдандың, бірақ ол тек қалыпты жағдайда дұрыс."):
            self.assertFalse(says_right(text))
        for text in ("Дұрыс: формуланы қолдандың.", "Ответ верный.", "Верно. Угол учтён."):
            self.assertTrue(says_right(text))
