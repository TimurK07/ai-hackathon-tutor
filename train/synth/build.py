"""Собирает синтетические задачи из генераторов train/synth/gen_*.py.

Каждый генератор отдаёт generate(rng) -> list[dict] и список HOLDOUT_TOPICS.
Записи по темам из HOLDOUT_TOPICS не идут в обучение: это «невиданные» темы, на них
меряем, как модель переносится на темы, которых нет в обучении (в закрытом наборе
жюри таких 100 записей из 500).

  python -m train.synth.build                 # все генераторы -> data/synth_*.csv
  python -m train.synth.build --only math     # проверить один генератор, без записи
"""

from __future__ import annotations

import argparse
import collections
import csv
import importlib
import random
from pathlib import Path

from train.synth.common import FIELDS, ROOT, problems

SUBJECTS = ["math", "physics", "chemistry", "informatics"]


def existing_topics() -> set[str]:
    with open(ROOT / "data" / "train.csv", encoding="utf-8") as f:
        return {r["topic"] for r in csv.DictReader(f)}


def run(subject: str, seed: int) -> tuple[list[dict], set[str]]:
    mod = importlib.import_module(f"train.synth.gen_{subject}")
    rows = mod.generate(random.Random(seed))
    return rows, set(getattr(mod, "HOLDOUT_TOPICS", []))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", choices=SUBJECTS)
    ap.add_argument("--seed", type=int, default=2026)
    args = ap.parse_args()

    old = existing_topics()
    train_rows, hold_rows, bad = [], [], 0
    for i, subj in enumerate([args.only] if args.only else SUBJECTS):
        rows, holdout = run(subj, args.seed + i)
        seen = set()
        for r in rows:
            errs = problems(r)
            if r["topic"] in old:
                errs.append(f"тема «{r['topic']}» уже есть в train.csv")
            if r["subject"] != subj:
                errs.append(f"subject {r['subject']} != {subj}")
            key = (r["task"], r["student_answer"])
            if key in seen:
                errs.append("дубликат")
            seen.add(key)
            if errs:
                bad += 1
                print(f"  ✗ [{subj}/{r['topic']}/{r['language']}] {r['task'][:70]}…: {'; '.join(errs)}")
                continue
            (hold_rows if r["topic"] in holdout else train_rows).append(r)

        ok = [r for r in train_rows + hold_rows if r["subject"] == subj]
        by_topic = collections.Counter(r["topic"] for r in ok)
        print(f"{subj}: {len(ok)} записей, тем {len(by_topic)} (holdout: {sorted(holdout)})")
        for t, n in sorted(by_topic.items()):
            langs = collections.Counter(r["language"] for r in ok if r["topic"] == t)
            right = sum(r["is_correct"] == "true" for r in ok if r["topic"] == t)
            print(f"   {t}: {n} (kk {langs['kk']}, ru {langs['ru']}, верных {right})")

    print(f"итого: обучение {len(train_rows)}, holdout {len(hold_rows)}, отброшено {bad}")
    if args.only:
        return
    for name, rows in (("synth_train.csv", train_rows), ("synth_holdout.csv", hold_rows)):
        with open(ROOT / "data" / name, "w", encoding="utf-8", newline="") as f:
            w = csv.DictWriter(f, fieldnames=FIELDS)
            w.writeheader()
            for j, r in enumerate(rows, 1):
                w.writerow({**r, "id": f"s{j}"})
        print("записано", ROOT / "data" / name)


if __name__ == "__main__":
    main()
