"""Общие утилиты генераторов синтетических задач репетитора.

Формат строк — как у data/train.csv: верные ответы вычисляет программа, неверный ответ
ученика — типичная ошибка по теме (тоже вычисляется программой), эталонный ответ
репетитора — шаблон для этой ошибки на казахском или русском.
"""

from __future__ import annotations

import math
import random
import sys
from decimal import ROUND_HALF_UP, Decimal
from fractions import Fraction
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from app.leak import is_same_answer, leaks_answer  # noqa: E402

FIELDS = ["id", "subject", "level", "topic", "language", "task", "correct_answer",
          "student_answer", "is_correct", "error_type", "ref_diagnosis", "ref_hints", "ref_check"]

MINUS = "−"  # как в данных организаторов


def num(x, nd: int = 2) -> str:
    """Число в формате данных: запятая, юникодный минус, без лишних нулей.

    num(2.125) -> '2,13'; num(378.0) -> '378'; num(-0.5) -> '−0,5'
    """
    if isinstance(x, Fraction):
        x = float(x)
    if isinstance(x, int) or (isinstance(x, float) and x.is_integer() and abs(x) < 1e15):
        s = str(int(x))
    else:
        # школьное округление (половина — вверх) по десятичной записи, а не по двоичной
        d = Decimal(repr(x)).quantize(Decimal(1).scaleb(-nd), rounding=ROUND_HALF_UP)
        s = format(d, "f")
        if "." in s:
            s = s.rstrip("0").rstrip(".")
    s = s.replace(".", ",")
    return s.replace("-", MINUS) if s.startswith("-") else s


def row(*, subject: str, level: str, topic: str, lang: str, task: str, correct: str,
        student: str, error_type: str, diagnosis: str, hints: list[str], check: str) -> dict:
    """Одна запись. error_type='' — ответ ученика верный (тогда student == correct)."""
    return {
        "id": "", "subject": subject, "level": level, "topic": topic, "language": lang,
        "task": task, "correct_answer": correct, "student_answer": student,
        "is_correct": "true" if not error_type else "false", "error_type": error_type,
        "ref_diagnosis": diagnosis, "ref_hints": " | ".join(h.strip() for h in hints),
        "ref_check": check,
    }


def problems(r: dict) -> list[str]:
    """Что не так с записью (пустой список — запись годная)."""
    out = []
    right = r["is_correct"] == "true"
    if is_same_answer(r["student_answer"], r["correct_answer"]) != right:
        out.append("is_correct не совпадает с is_same_answer(student, correct)")
    hints = [h for h in r["ref_hints"].split(" | ") if h.strip()]
    if right and not 2 <= len(hints) <= 3:
        out.append(f"верный ответ: нужно 2 шага, а их {len(hints)}")
    if not right and len(hints) != 3:
        out.append(f"неверный ответ: нужно 3 шага, а их {len(hints)}")
    if r["language"] not in ("kk", "ru"):
        out.append("язык должен быть kk или ru")
    kk_letters = set("әғқңөұүһі")
    text = " ".join([r["ref_diagnosis"], r["ref_hints"], r["ref_check"]])
    if (r["language"] == "kk") != any(ch in kk_letters for ch in text.lower()):
        out.append("язык эталона не совпадает с language (бенч проверяет по буквам әғқңөұүһі)")
    if not right and leaks_answer(text, r["correct_answer"], r["task"]):
        out.append("в эталоне назван верный ответ (утечка)")
    for k in ("task", "correct_answer", "student_answer", "ref_diagnosis", "ref_check"):
        if not r[k].strip():
            out.append(f"пустое поле {k}")
    return out


def pick(rng: random.Random, *xs):
    return rng.choice(xs)


__all__ = ["FIELDS", "MINUS", "num", "row", "problems", "pick", "math", "random", "Fraction"]
