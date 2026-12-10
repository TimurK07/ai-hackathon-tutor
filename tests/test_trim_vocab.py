import tempfile
import unittest
from pathlib import Path
from unittest import mock

try:
    import numpy as np
    from gguf import GGUFReader, GGUFWriter
except ImportError:  # gguf-py и numpy нужны только для обрезки словаря, в CI их нет
    raise unittest.SkipTest("нет gguf-py или numpy")

from train import trim_vocab
from train.trim_vocab import (BYTE_DECODER, allowed_text, closure, filter_merges, merge_parents,
                              select_tokens, trim)

BYTE_ENCODER = {b: ch for ch, b in BYTE_DECODER.items()}


def bl(text: str) -> str:
    """Строка токена в байтовой кодировке GPT-2."""
    return "".join(BYTE_ENCODER[b] for b in text.encode("utf-8"))


class AllowedTextTest(unittest.TestCase):
    def test_keeps_tutor_alphabet(self):
        for text in [" квадрат", "ның", " Қазақстан", "«Б", " км", "(X", "*x", " m", "²", " =",
                     "\n\n", " α", "°", " –", "ұ", "℃", "−", "\u00ad", " µ", "😀"]:
            self.assertTrue(allowed_text(text), text)

    def test_drops_other_scripts_and_long_latin(self):
        for text in ["的", " international", "Hello", "мm", "((x", "مرحبا", " データ", "é", ""]:
            self.assertFalse(allowed_text(text), text)

    def test_long_latin_only_for_common_words(self):
        self.assertTrue(allowed_text(" current", long_latin=True))
        self.assertFalse(allowed_text(" current"))
        self.assertFalse(allowed_text(" ток current", long_latin=True))


class MergeTest(unittest.TestCase):
    merges = ["a b", "ab c", "b c", "x y"]

    def test_closure_adds_ancestors(self):
        parents = merge_parents(self.merges)
        self.assertEqual(closure({"abc"}, parents), {"abc", "ab", "a", "b", "c"})

    def test_filter_keeps_merges_inside_vocabulary(self):
        kept = {"a", "b", "c", "ab", "abc", "x", "y"}
        self.assertEqual(filter_merges(self.merges, kept), ["a b", "ab c"])


def write_gguf(path: Path, tokens, types, merges, eos):
    writer = GGUFWriter(path, arch="llama")
    writer.add_tokenizer_model("gpt2")
    writer.add_token_list(tokens)
    writer.add_token_types(types)
    writer.add_token_merges(merges)
    writer.add_eos_token_id(eos)
    writer.add_tensor("token_embd.weight", np.arange(len(tokens) * 4, dtype=np.float32).reshape(-1, 4))
    writer.add_tensor("blk.0.attn_norm.weight", np.full(4, 0.5, dtype=np.float32))
    writer.write_header_to_file()
    writer.write_kv_data_to_file()
    writer.write_tensors_to_file()
    writer.close()


class TrimTest(unittest.TestCase):
    def setUp(self):
        self.tokens = ["a", "b", "c", BYTE_ENCODER[0xD0], BYTE_ENCODER[0xBA], "ab", "abc",
                       bl("的"), bl(" international"), bl("к"), bl(" км"), "<|im_end|>"]
        self.types = [1] * 11 + [3]
        # «к» = Ð + º, « км» = « к» + «м»: для простоты задаём только нужные слияния
        self.merges = ["a b", "ab c", f"{BYTE_ENCODER[0xD0]} {BYTE_ENCODER[0xBA]}"]

    def test_select_keeps_rules_data_specials_and_ancestors(self):
        with mock.patch.object(trim_vocab, "ROW_MULTIPLE", 1):
            keep = select_tokens(self.tokens, self.types, self.merges, {"abc"})
        kept = {self.tokens[i] for i in keep}
        self.assertIn("abc", kept)
        self.assertIn("ab", kept)            # предок токена из данных
        self.assertIn(bl("к"), kept)         # кириллица по правилу
        self.assertIn(bl(" км"), kept)
        self.assertIn("<|im_end|>", kept)    # служебный токен
        self.assertNotIn(bl("的"), kept)
        self.assertNotIn(bl(" international"), kept)
        self.assertEqual(keep, sorted(keep))

    def test_unknown_data_token_fails(self):
        with self.assertRaises(ValueError):
            select_tokens(self.tokens, self.types, self.merges, {"zzz"})

    def test_trim_copies_rows_and_remaps_ids(self):
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(trim_vocab, "ROW_MULTIPLE", 1):
            src, dst = Path(tmp) / "in.gguf", Path(tmp) / "out.gguf"
            write_gguf(src, self.tokens, self.types, self.merges, eos=11)
            stats = trim(src, dst, {"abc"})
            out = GGUFReader(dst)
            tokens = out.fields["tokenizer.ggml.tokens"].contents()
            self.assertEqual(stats["tokens_after"], len(tokens))
            self.assertEqual(tokens[out.fields["tokenizer.ggml.eos_token_id"].contents()], "<|im_end|>")
            self.assertEqual(len(out.fields["tokenizer.ggml.token_type"].contents()), len(tokens))
            self.assertNotIn(bl("的"), tokens)
            emb = {t.name: t.data for t in out.tensors}
            original = np.arange(len(self.tokens) * 4, dtype=np.float32).reshape(-1, 4)
            for new, token in enumerate(tokens):
                np.testing.assert_array_equal(emb["token_embd.weight"][new], original[self.tokens.index(token)])
            np.testing.assert_array_equal(emb["blk.0.attn_norm.weight"], np.full(4, 0.5, dtype=np.float32))
            self.assertEqual(out.fields["tokenizer.ggml.merges"].contents(), self.merges)


if __name__ == "__main__":
    unittest.main()
