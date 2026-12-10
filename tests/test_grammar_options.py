import os
import unittest
from unittest.mock import Mock, patch

from app.tutor import ANSWER_GRAMMAR, PREFILL_HEAD, PREFILL_TAIL, LlamaCppBackend, continuation_grammar, parse_answer

WRONG = {"subject": "math", "language": "ru", "task": "Найди 2 + 3.", "correct_answer": "5", "student_answer": "6"}


def root(grammar: str) -> str:
    return grammar.splitlines()[0]


class JsonPrefill(unittest.TestCase):
    def test_continuation_starts_inside_diagnosis(self):
        line = root(continuation_grammar(WRONG))
        self.assertEqual(line, root(ANSWER_GRAMMAR).replace('"{\\"diagnosis\\": " str', 'char+ "\\""'))
        self.assertTrue(line.startswith('root ::= char+ "\\"" ", \\"hint_steps\\": ['))

    def _generate(self, content: str, finish: str):
        backend = LlamaCppBackend()
        reply = Mock()
        reply.json.return_value = {"choices": [{"message": {"content": content}, "finish_reason": finish}]}
        backend.session = Mock()
        backend.session.post.return_value = reply
        with patch.dict(os.environ, {"JSON_PREFILL": "1"}):
            raw = backend.generate(WRONG, [])
        body = backend.session.post.call_args.kwargs["json"]
        return raw, body

    def test_request_and_reassembled_answer(self):
        tail = 'Ты сложил неверно.", "hint_steps": ["Сложи единицы", "Проверь сумму", "Сверь с условием"], ' \
               '"check_question": "Сколько будет 3 + 2?'
        # llama-server отдаёт начатый ответ вместе с продолжением; без начала тоже собираем верно
        for content in (PREFILL_HEAD + tail, tail):
            with self.subTest(with_head=content.startswith(PREFILL_HEAD)):
                raw, body = self._generate(content, "stop")
                self.assertEqual(body["messages"][-1], {"role": "assistant", "content": PREFILL_HEAD})
                self.assertEqual(body["stop"], [PREFILL_TAIL])
                self.assertTrue(root(body["grammar"]).startswith("root ::= char+"))
                self.assertEqual(raw, PREFILL_HEAD + tail + PREFILL_TAIL)
                parsed = parse_answer(raw)
                self.assertEqual(parsed.diagnosis, "Ты сложил неверно.")
                self.assertEqual(len(parsed.hint_steps), 3)
                self.assertEqual(parsed.check_question, "Сколько будет 3 + 2?")

    def test_cut_by_length_is_not_closed(self):
        raw, _ = self._generate(PREFILL_HEAD + 'Ты сложил неверно.", "hint_steps": ["Сложи', "length")
        self.assertEqual(raw, PREFILL_HEAD + 'Ты сложил неверно.", "hint_steps": ["Сложи')


if __name__ == "__main__":
    unittest.main()
