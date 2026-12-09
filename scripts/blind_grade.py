#!/usr/bin/env python3
"""Blind grading of several candidates' answers on one task set.

  pack   --cases CSV --answers NAME=bench.json ... --out DIR [--chunk 24] [--seed S]
  score  --dir DIR

`pack` puts every candidate's answer to a task under a random letter (identical
answers share one letter) and splits the tasks into packets for graders:
DIR/review/packet-NN.json with DIR/review/ballot-NN.json to fill in. The letter
key stays in DIR/private/key.json, which graders must not see. The rubric is
the one of scripts/transfer_eval.py: five 0/1 marks V, D, H, Q, F per answer.
`score` decodes the ballots and prints per-candidate totals and pairwise wins.
Answers that were template fallbacks (latency under 0.2 s) are marked in the
summary, so a crashed service cannot pass for a weak model.
"""
from __future__ import annotations

import argparse
import hashlib
import hmac
import itertools
import json
import secrets
import string
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from transfer_eval import RUBRIC, cases  # noqa: E402

INSTRUCTIONS = (
    "Оцените каждый ответ (буквы A, B, …) пятью нулями/единицами в порядке VDHQF по рубрике. "
    "Опирайтесь на условие, верный ответ, ответ ученика и ожидаемую причину ошибки (expected_reason), "
    "а также на предметные знания: эквивалентное верное объяснение засчитывается, правдоподобная, "
    "но неверная причина — нет. Для null запишите 00000. В note одной фразой укажите главное "
    "различие между ответами. Заполните все строки бланка и ничего другого не меняйте."
)


def _load(path: Path) -> dict:
    data = json.loads(path.read_text(encoding="utf-8"))
    return {a["id"]: a for a in data["answers"]}


def pack(args):
    rows = cases(args.cases)
    sources = {}
    for spec in args.answers:
        name, _, path = spec.partition("=")
        sources[name] = _load(Path(path))
    seed = args.seed or secrets.token_hex(16)
    order = sorted(rows, key=lambda i: hmac.digest(seed.encode(), f"order/{i}".encode(), "sha256"))
    key, items = {}, []
    for i in order:
        groups = {}
        for name, answers in sources.items():
            rec = answers.get(i)
            answer = rec["answer"] if rec else None
            fallback = bool(rec) and rec.get("latency", 1) < 0.2
            text = json.dumps(answer, ensure_ascii=False, sort_keys=True)
            groups.setdefault(text, {"answer": answer, "names": []})["names"].append(
                name + ("*" if fallback else ""))
        shuffled = sorted(groups.values(), key=lambda g: hmac.digest(
            seed.encode(), f"{i}/{'|'.join(g['names'])}".encode(), "sha256"))
        labels = dict(zip(string.ascii_uppercase, shuffled))
        key[i] = {label: g["names"] for label, g in labels.items()}
        row = rows[i]
        items.append({
            **{k: row[k] for k in ("id", "subject", "language", "task", "correct_answer", "student_answer")},
            "student_correct": row["student_correct"] == "1",
            "expected_reason": row["expected_reason"], "expected_method": row["expected_method"],
            "answers": {label: g["answer"] for label, g in labels.items()},
        })
    out = Path(args.out)
    (out / "review").mkdir(parents=True, exist_ok=False)
    (out / "private").mkdir(mode=0o700)
    (out / "private" / "key.json").write_text(json.dumps(
        {"seed": seed, "cases": str(args.cases), "sources": list(sources), "key": key},
        ensure_ascii=False, indent=1), encoding="utf-8")
    for n, start in enumerate(range(0, len(items), args.chunk), 1):
        part = items[start:start + args.chunk]
        (out / "review" / f"packet-{n:02d}.json").write_text(json.dumps(
            {"rubric": RUBRIC, "instructions": INSTRUCTIONS, "items": part},
            ensure_ascii=False, indent=1), encoding="utf-8")
        (out / "review" / f"ballot-{n:02d}.json").write_text(json.dumps(
            {"rows": [{"id": it["id"], "grades": {label: "" for label in it["answers"]}, "note": ""}
                      for it in part]}, ensure_ascii=False, indent=1), encoding="utf-8")
    total = sum(len(it["answers"]) for it in items)
    print(f"{len(items)} задач, {total} разных ответов, пакетов: {n}; ключ: {out / 'private' / 'key.json'}")


def score(args):
    out = Path(args.dir)
    meta = json.loads((out / "private" / "key.json").read_text(encoding="utf-8"))
    rows = cases(Path(meta["cases"]))
    names = meta["sources"]
    marks = {name: {} for name in names}
    fallbacks = {name: 0 for name in names}
    for ballot in sorted((out / "review").glob("ballot-*.json")):
        for row in json.loads(ballot.read_text(encoding="utf-8"))["rows"]:
            labels = meta["key"][row["id"]]
            if set(row["grades"]) != set(labels):
                raise ValueError(f"{ballot.name} {row['id']}: буквы не совпадают с ключом")
            for label, grade in row["grades"].items():
                if not isinstance(grade, str) or len(grade) != 5 or set(grade) - set("01"):
                    raise ValueError(f"{ballot.name} {row['id']} {label}: нужна строка из пяти 0/1")
                for name in labels[label]:
                    clean = name.rstrip("*")
                    marks[clean][row["id"]] = grade
                    fallbacks[clean] += name.endswith("*")
    graded = set.intersection(*(set(m) for m in marks.values()))
    if len(graded) < len(meta["key"]):
        print(f"оценено {len(graded)} из {len(meta['key'])} задач", file=sys.stderr)

    def totals(ids):
        return {name: [sum(marks[name][i][j] == "1" for i in ids) for j in range(5)] for name in names}

    groups = {"всего": sorted(graded)}
    for field in ("language", "subject"):
        for value in sorted({rows[i][field] for i in graded}):
            groups[f"{field}={value}"] = [i for i in graded if rows[i][field] == value]
    print(f"{'группа':<22}{'кандидат':<26}  n    V    D    H    Q    F  все5")
    for label, ids in groups.items():
        for name, t in totals(ids).items():
            full = sum(marks[name][i] == "11111" for i in ids)
            print(f"{label:<22}{name:<26}{len(ids):>3} " + " ".join(f"{v:>4}" for v in t) + f" {full:>5}")
    print("\nпопарно по D+H+Q (победы первого / второго / ничьи):")
    for a, b in itertools.combinations(names, 2):
        wins = [sum(marks[a][i][j] == "1" for j in (1, 2, 3)) - sum(marks[b][i][j] == "1" for j in (1, 2, 3))
                for i in graded]
        print(f"  {a} vs {b}: {sum(w > 0 for w in wins)} / {sum(w < 0 for w in wins)} / {wins.count(0)}")
    print("шаблонные ответы (сбой сервиса):", fallbacks)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("pack")
    p.add_argument("--cases", type=Path, required=True)
    p.add_argument("--answers", nargs="+", required=True, help="NAME=bench.json")
    p.add_argument("--out", required=True)
    p.add_argument("--chunk", type=int, default=24)
    p.add_argument("--seed")
    p.set_defaults(func=pack)
    s = sub.add_parser("score")
    s.add_argument("--dir", required=True)
    s.set_defaults(func=score)
    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
