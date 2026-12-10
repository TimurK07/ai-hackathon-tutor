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
import zlib
from pathlib import Path

from train.synth.common import FIELDS, ROOT, problems

SUBJECTS = ["math", "physics", "chemistry", "informatics"]

# Темы, близкие к отложенным: их не добавляем в обучение, чтобы проверка переноса
# на data/synth_holdout.csv оставалась честной.
HOLDOUT_SIBLINGS = {
    "теорема синусов", "дисперсия случайной величины", "закон Бойля — Мариотта",
    "работа газа при изобарном процессе", "плавание тел", "температурный коэффициент скорости реакции",
    "молярная масса газа по относительной плотности", "объём видеофайла",
    "число путей в прямоугольной сетке", "число программ исполнителя",
}


# Дополнительные модули gen_<предмет>_<буква>.py по 8 тем. Список явный, чтобы
# data/synth_train.csv однозначно воспроизводился из ревизии.
EXTRA_MODULES = ["gen_math_b", "gen_physics_a", "gen_physics_b", "gen_chemistry_b", "gen_informatics_b", "gen_chemistry_a", "gen_math_a", "gen_informatics_a",
                 "gen_math_c", "gen_math_d", "gen_physics_c", "gen_physics_d", "gen_informatics_c", "gen_informatics_d"]


def extra_modules() -> list[str]:
    return list(EXTRA_MODULES)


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
    ap.add_argument("--module", help="проверить один дополнительный модуль, без записи")
    ap.add_argument("--seed", type=int, default=2026)
    args = ap.parse_args()
    if args.module:
        # темы основных генераторов и других модулей тоже считаются занятыми
        base = [r for i, subj in enumerate(SUBJECTS) for r in run(subj, args.seed + i)[0]]
        others = [m for m in extra_modules() if m != args.module]
        before = len(base)
        bad_others = add_extra(args, base, [], others, tolerant=True)
        if bad_others:
            print(f"(в других модулях отброшено {bad_others}, это их проблема)")
        n0 = len(base)
        bad = add_extra(args, base, [], [args.module], verbose=True)
        print(f"{args.module}: годных {len(base) - n0}, отброшено {bad} (основных записей {before})")
        raise SystemExit(1 if bad else 0)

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

    if not args.only:
        bad += add_extra(args, train_rows, hold_rows, extra_modules())

    print(f"итого: обучение {len(train_rows)}, holdout {len(hold_rows)}, отброшено {bad}")
    if args.only or bad:
        if bad:
            raise SystemExit("есть отброшенные записи: исправьте генераторы, файлы не записаны")
        return
    for name, rows in (("synth_train.csv", train_rows), ("synth_holdout.csv", hold_rows)):
        with open(ROOT / "data" / name, "w", encoding="utf-8", newline="") as f:
            w = csv.DictWriter(f, fieldnames=FIELDS)
            w.writeheader()
            for j, r in enumerate(rows, 1):
                w.writerow({**r, "id": f"s{j}"})
        print("записано", ROOT / "data" / name)


def add_extra(args, train_rows: list[dict], hold_rows: list[dict], modules: list[str],
              verbose: bool = False, tolerant: bool = False) -> int:
    """Добавляет записи дополнительных модулей в обучение. Возвращает число отброшенных."""
    taken = existing_topics() | {r["topic"] for r in train_rows + hold_rows}
    seen_tasks = {(r["task"], r["student_answer"]) for r in train_rows + hold_rows}
    bad = 0
    for name in modules:
        try:
            mod = importlib.import_module(f"train.synth.{name}")
            subj = mod.SUBJECT
            rows = mod.generate(random.Random(args.seed + zlib.crc32(name.encode()) % 100000))
        except Exception as e:  # noqa: BLE001
            if not tolerant:
                raise
            print(f"  (модуль {name} пропущен: {type(e).__name__}: {e})")
            continue
        topics = collections.Counter(r["topic"] for r in rows)
        for t in topics:
            if t in taken:
                print(f"  ✗ [{name}] тема «{t}» уже есть в данных")
                bad += topics[t]
            if t in HOLDOUT_SIBLINGS:
                print(f"  ✗ [{name}] тема «{t}» близка к отложенной")
                bad += topics[t]
        for r in rows:
            if r["topic"] in taken or r["topic"] in HOLDOUT_SIBLINGS:
                continue
            errs = problems(r)
            if r["subject"] != subj or subj not in SUBJECTS:
                errs.append(f"subject {r['subject']}")
            key = (r["task"], r["student_answer"])
            if key in seen_tasks:
                errs.append("дубликат")
            seen_tasks.add(key)
            if errs:
                bad += 1
                print(f"  ✗ [{name}/{r['topic']}/{r['language']}] {r['task'][:70]}…: {'; '.join(errs)}")
                continue
            train_rows.append(r)
        taken |= set(topics)
        print(f"{name} ({subj}): {sum(topics.values())} записей, тем {len(topics)}")
        if verbose:
            for t, n in topics.items():
                errs = collections.Counter(r["error_type"] for r in rows if r["topic"] == t)
                print(f"   {t}: {n} {dict(errs)}")
    return bad


if __name__ == "__main__":
    main()
