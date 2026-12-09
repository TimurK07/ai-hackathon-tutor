"""Переформулировки только официального data/train.csv.

    python -m train.paraphrase
    python -m train.paraphrase --per-group 0 --out /tmp/augmented.csv

Для внутренней валидации сначала разбейте оригиналы на части. Передайте
--train-ids с идентификаторами только обучающей части (по одному на строку).
Затем используйте исходную обучающую часть и полученный CSV в --train.
В каждой новой строке source_id указывает на id её исходной задачи.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
from collections import Counter, defaultdict
from pathlib import Path

from train import paraphrase_chem, paraphrase_info, paraphrase_math, paraphrase_physics
from train.synth.common import FIELDS, problems

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "data/train.csv"
OUTPUT = ROOT / "data/paraphrase_train.csv"
OUTPUT_FIELDS = [*FIELDS, "source_id"]


def rewrite(row, variant):
    if variant not in (0, 1):
        raise ValueError("variant должен быть 0 или 1")
    if row["language"] not in ("ru", "kk"):
        return None
    if row["subject"] == "math":
        return paraphrase_math.rewrite(row, variant)
    if row["subject"] == "informatics":
        return paraphrase_info.rewrite(row, variant)
    if row["subject"] == "chemistry":
        return paraphrase_chem.rewrite(row, variant)
    if row["subject"] == "physics":
        rule = paraphrase_physics.RULES.get(row["topic"])
        return rule.rewrite(row, variant) if rule else None
    return None


def stable_rank(seed, source_id):
    return hashlib.sha256(f"{seed}/{source_id}".encode("utf-8")).digest()


def generate(rows, *, per_group=8, seed=2026, train_ids=None):
    """Один вариант на исходник. Квоты по предмету, теме и языку."""
    if per_group < 0:
        raise ValueError("per_group должен быть неотрицательным")
    ids = {r["id"] for r in rows}
    if len(ids) != len(rows) or "" in ids:
        raise ValueError("идентификаторы оригиналов должны быть уникальными и непустыми")
    if train_ids is not None and not train_ids <= ids:
        raise ValueError("список train_ids содержит неизвестные исходные id")
    # Исключаем и дословно повторённые задачи, если хотя бы один такой исходник
    # отложен для внутренней валидации. Явно фиксируем provenance каждой копии.
    blocked = set() if train_ids is None else {
        (r["language"], r["task"]) for r in rows if r["id"] not in train_ids
    }
    seen = {(r["language"], r["task"], r["student_answer"]) for r in rows}
    groups = defaultdict(list)
    for row in rows:
        if (row["language"], row["task"]) in blocked:
            continue
        if train_ids is not None and row["id"] not in train_ids:
            continue
        groups[(row["subject"], row["topic"], row["language"])].append(row)

    output = []
    for _, group in sorted(groups.items()):
        # Интерливинг сохраняет долю верных и неверных ответов при малой квоте.
        by_verdict = defaultdict(list)
        for row in sorted(group, key=lambda r: stable_rank(seed, r["id"])):
            by_verdict[row["is_correct"]].append(row)
        weighted = []
        for bucket in by_verdict.values():
            for index, row in enumerate(bucket):
                weighted.append(((index + 0.5) / len(bucket), row["id"], row))
        accepted = 0
        for _, _, row in sorted(weighted):
            # По возможности поровну представляем обе новые постановки.
            for variant in (accepted % 2, 1 - accepted % 2):
                task = rewrite(row, variant)
                task_key = (row["language"], task, row["student_answer"])
                if task is None or task_key in seen:
                    continue
                updated = {**row, "id": f"p{row['id']}-{variant + 1}", "source_id": row["id"], "task": task}
                if problems(updated):
                    continue
                seen.add(task_key)
                output.append(updated)
                accepted += 1
                break
            if per_group and accepted >= per_group:
                break
    return output


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out", type=Path, default=OUTPUT)
    ap.add_argument("--seed", type=int, default=2026)
    ap.add_argument("--per-group", type=int, default=8,
                    help="максимум строк на пару тема/язык; 0 — все подходящие исходники")
    ap.add_argument("--train-ids", type=Path, help="id обучающих оригиналов, по одному на строку")
    args = ap.parse_args()
    if args.out.resolve() == SOURCE.resolve():
        ap.error("путь вывода совпадает с официальным источником")
    with SOURCE.open(encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))
    train_ids = None
    if args.train_ids:
        train_ids = set(args.train_ids.read_text(encoding="utf-8").splitlines())
    output = generate(rows, per_group=args.per_group, seed=args.seed, train_ids=train_ids)
    with args.out.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=OUTPUT_FIELDS, lineterminator="\n")
        writer.writeheader()
        writer.writerows(output)
    print(f"Записано {len(output)} строк в {args.out}.")
    for (subject, lang), count in sorted(Counter((r["subject"], r["language"]) for r in output).items()):
        print(f"  {subject}/{lang}: {count}")


if __name__ == "__main__":
    main()
