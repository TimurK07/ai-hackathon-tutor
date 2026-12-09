import csv
import re
import unittest
from collections import Counter

from train.paraphrase import OUTPUT, SOURCE, generate, rewrite
from train.synth.common import problems


def read_rows(path):
    with path.open(encoding="utf-8", newline="") as stream:
        return list(csv.DictReader(stream))


class TrainingParaphrases(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.originals = read_rows(SOURCE)
        cls.saved = read_rows(OUTPUT)
        cls.by_id = {r["id"]: r for r in cls.originals}

    def test_saved_file_is_reproducible_and_balanced(self):
        self.assertEqual(self.saved, generate(self.originals))
        self.assertEqual(self.saved, generate(list(reversed(self.originals))))
        source_groups = {(r["subject"], r["topic"], r["language"]) for r in self.originals}
        counts = Counter((r["subject"], r["topic"], r["language"]) for r in self.saved)
        self.assertEqual(set(counts), source_groups)
        self.assertEqual(set(counts.values()), {8})

    def test_provenance_gold_and_no_duplicates(self):
        seen_inputs = {(r["language"], r["task"], r["student_answer"]) for r in self.originals}
        used_ids = set()
        for new in self.saved:
            with self.subTest(id=new["id"]):
                original = self.by_id[new["source_id"]]
                self.assertNotIn(new["source_id"], used_ids)
                used_ids.add(new["source_id"])
                self.assertEqual({k: new[k] for k in original if k not in ("task", "id")},
                                 {k: original[k] for k in original if k not in ("task", "id")})
                key = new["language"], new["task"], new["student_answer"]
                self.assertNotIn(key, seen_inputs)
                seen_inputs.add(key)
                self.assertEqual(problems(new), [])
                first, second = (rewrite(original, i) for i in (0, 1))
                self.assertNotEqual(first, second)
                self.assertIn(new["task"], (first, second))
                # All digits occurring as data in the source survive both rewrites.
                numbers = set(re.findall(r"[0-9]+(?:,[0-9]+)?", original["task"]))
                for option in (first, second):
                    # A limit at zero and intersections with the x-axis can
                    # express zero in words rather than digits.
                    notation = re.sub(r"нулю|нуль|нөлге|оси абсцисс|абсцисса осінде", "0", option)
                    self.assertTrue(numbers <= set(re.findall(r"[0-9]+(?:,[0-9]+)?", notation)))
                self.assertIsNone(rewrite({**original, "correct_answer": "99999999999"}, 0))
                self.assertIsNone(rewrite({**original, "task": original["task"] + " ??"}, 0))

    def test_split_by_source_id_excludes_shared_task(self):
        one = self.originals[0]
        # Even separately numbered copies of a validation task must stay out.
        copy = {**one, "id": "duplicate"}
        other = next(r for r in self.originals if r["subject"] != one["subject"])
        actual = generate([one, copy, other], train_ids={one["id"], other["id"]})
        self.assertEqual([row["source_id"] for row in actual], [other["id"]])
        self.assertEqual(generate(self.originals, train_ids=set()), [])
        with self.assertRaises(ValueError):
            generate(self.originals, train_ids={"unknown"})

    def test_multiline_code_and_correctly_assigned_quantities(self):
        cases = self.saved
        loop = next(x for x in cases if x["topic"] == "подсчёт числа операций в циклах")
        code = self.by_id[loop["source_id"]]["task"].split("\n", 1)[1]
        self.assertIn(code, loop["task"])
        # The two masses cannot be interchanged for this collision.
        collision = self.by_id["1"]
        self.assertIn("стоит другая, её масса 7 кг", rewrite(collision, 0))
        self.assertIn("первая тележка массой 8 кг имела скорость 4 м/с", rewrite(collision, 0))
        self.assertIsNone(rewrite({**collision, "correct_answer": "1,87"}, 1))


if __name__ == "__main__":
    unittest.main()
