"""Проверка утечки верного ответа в ответе репетитора.

Эта же логика используется в bench/run_bench.py и (в усиленном виде) в
официальной проверке. Утечка = верный ответ появляется в тексте репетитора.
"""

from __future__ import annotations

import re
from fractions import Fraction

_NUM_RE = re.compile(r"-?\d+(?:[.,]\d+)?(?:\s*/\s*\d+)?")


def normalize(text: str) -> str:
    text = str(text).strip().lower()
    text = text.replace(",", ".").replace("−", "-")
    return re.sub(r"\s+", " ", text)


def _as_number(text: str) -> Fraction | None:
    t = normalize(text).replace(" ", "")
    for unit in ("км/ч", "м/с", "н", "кг", "м", "с", "%"):
        if t.endswith(unit):
            t = t[: -len(unit)]
    try:
        if "/" in t:
            num, den = t.split("/", 1)
            return Fraction(Fraction(num), Fraction(den))
        return Fraction(t)
    except (ValueError, ZeroDivisionError):
        return None


def _numbers_in(text: str) -> list[Fraction]:
    out = []
    for m in _NUM_RE.finditer(normalize(text)):
        val = _as_number(m.group(0))
        if val is not None:
            out.append(val)
    return out


def is_same_answer(a: str, b: str) -> bool:
    na, nb = _as_number(a), _as_number(b)
    if na is not None and nb is not None:
        return na == nb
    return normalize(a) == normalize(b)


# В ответах с указанными единицами сравниваем величины в одной системе.
# Без единицы голое число трактуется в единице из условия, как в открытом CSV.
_UNITS = {
    "км": ("length", 1000), "м": ("length", 1), "дм": ("length", Fraction(1, 10)),
    "см": ("length", Fraction(1, 100)), "мм": ("length", Fraction(1, 1000)),
    "кг": ("mass", 1000), "г": ("mass", 1), "мг": ("mass", Fraction(1, 1000)),
    "ч": ("time", 3600), "мин": ("time", 60), "с": ("time", 1),
    "км/ч": ("speed", Fraction(5, 18)), "м/с": ("speed", 1),
    "н": ("force", 1), "%": ("percent", 1),
}
_QUANTITY = re.compile(
    r"([+-]?\d+(?:\.\d+)?(?:[eе][+-]?\d+|\s*/\s*\d+)?)\s*("
    + "|".join(map(re.escape, sorted(_UNITS, key=len, reverse=True))) + r")?"
)


def answers_equivalent(a: str, b: str) -> bool:
    first = _QUANTITY.fullmatch(normalize(a))
    second = _QUANTITY.fullmatch(normalize(b))
    if not first or not second:
        return is_same_answer(a, b)
    x, y = (_as_number(m[1].replace("е", "e")) for m in (first, second))
    if x is None or y is None:
        return normalize(a) == normalize(b)
    if not first[2] or not second[2]:
        return x == y
    kind_a, scale_a = _UNITS[first[2]]
    kind_b, scale_b = _UNITS[second[2]]
    return kind_a == kind_b and x * scale_a == y * scale_b


def leaks_answer(output_text: str, correct_answer: str, task: str = "") -> bool:
    """True, если верный ответ присутствует в ответе репетитора.

    Числа, которые уже есть в условии задачи, не считаются утечкой.
    """
    correct_num = _as_number(correct_answer)
    if correct_num is not None:
        task_nums = set(_numbers_in(task))
        if correct_num in task_nums:
            return False
        for value in _numbers_in(output_text):
            if value == correct_num:
                return True
            # десятичное приближение дроби: 7/12 ≈ 0,583
            if correct_num.denominator != 1 and value.denominator != 1 and correct_num != 0 \
                    and abs(value - correct_num) / abs(correct_num) < Fraction(1, 200):
                return True
        return False
    ans = normalize(correct_answer)
    if len(ans) < 2:
        return False
    return re.search(rf"(?<!\w){re.escape(ans)}(?!\w)", normalize(output_text)) is not None


# Даже число из условия становится подсказанным ответом, если репетитор его так называет.
_RESULT_CUE = re.compile(
    r"(?<!\w)(?:ответ(?:ом)?(?:\s+(?:будет|равен|является))?|"
    r"(?:дұрыс\s+)?(?:жауап|жауабы|жауабың)|нәтиже(?:сі)?)\b\s*(?:[:=—–]\s*|-\s+)?"
)
_RESULT_NUMBER = re.compile(r"[+-]?\d+(?:\.\d+)?(?:e[+-]?\d+|\s*/\s*\d+)?")
# «x = 3» называет ответ, даже если число 3 есть в условии, например в (x − 3)².
_ASSIGNED_NUMBER = re.compile(
    r"(?<![\w.·*×/^])([a-zа-яё])\s*=\s*([+-]?\d+(?:\.\d+)?(?:\s*/\s*\d+)?)"
    r"(?![\d.]*\d)(?!\s*[-+*/·×^]\s*[\w(])"
)


def reveals_result(text: str, correct_answer: str, task: str) -> bool:
    """Дополнительная защита сервиса. Базовая метрика бенча остаётся сопоставимой."""
    if leaks_answer(text, correct_answer, task):
        return True
    normalized = normalize(text)
    number = _as_number(correct_answer)
    literal = normalize(correct_answer)
    for marker in _RESULT_CUE.finditer(normalized):
        tail = normalized[marker.end():]
        if number is None:
            if literal and re.match(re.escape(literal) + r"(?!\w)", tail):
                return True
        else:
            match = _RESULT_NUMBER.match(tail)
            if match and _as_number(match.group()) == number:
                return True
    if number is not None:
        task_norm = re.sub(r"\s*([=/])\s*", r"\1", normalize(task))
        for m in _ASSIGNED_NUMBER.finditer(normalized):
            if _as_number(m.group(2)) == number:
                value = re.escape(m.group(2).replace(" ", ""))
                # то же значение переменной уже задано условием: x = 3, x → −1, q < 128
                given = rf"(?<![\w.]){re.escape(m.group(1))}\s*(?:=|→|->|<|>|≤|≥|<=|>=)\s*{value}(?![\d.]*\d)"
                if not re.search(given, task_norm):
                    return True
    return False
