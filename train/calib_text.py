"""Текст для imatrix: диалоги репетитора из train.csv в чат-шаблоне модели.

Матрица важности, посчитанная на «своих» данных (казахский и русский, формулы, JSON),
бережёт при квантовании именно те веса, которые нужны репетитору.
"""

from __future__ import annotations

import argparse
import csv
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.tutor import build_messages, reference_json  # noqa: E402


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--tokenizer", required=True)
    ap.add_argument("--csv", default=str(ROOT / "data" / "train.csv"))
    ap.add_argument("--n", type=int, default=400)
    ap.add_argument("--out", required=True)
    args = ap.parse_args()

    from transformers import AutoTokenizer
    tok = AutoTokenizer.from_pretrained(args.tokenizer)
    with open(args.csv, encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    random.Random(0).shuffle(rows)
    chunks = []
    for row in rows[: args.n]:
        msgs = build_messages(row, []) + [{"role": "assistant", "content": reference_json(row)}]
        chunks.append(tok.apply_chat_template(msgs, tokenize=False, enable_thinking=False))
    Path(args.out).write_text("\n".join(chunks), encoding="utf-8")
    print(f"calib: {len(chunks)} диалогов -> {args.out}")


if __name__ == "__main__":
    main()
