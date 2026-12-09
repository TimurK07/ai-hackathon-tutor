"""Числовая связь ответа ученика с верным ответом — подсказка модели для диагноза.

Модель видит оба числа, но модели на 0,8B трудно заметить, что ответ ученика ровно
в 60 раз больше верного (минуты вместо секунд), в 2 раза меньше (забыта вторая
половина, второй канал), отличается только знаком или на единицу (граница
диапазона). Связь вычисляется программно для любой темы, без знания задачи, и
подаётся в промпт одной строкой.

В эталонных ответах таких фраз нет, поэтому модель учится опираться на связь в
диагнозе, а не пересказывать её ученику: пересказ раскрыл бы верный ответ, и
`mentions_relation` отбрасывает такие фрагменты.

Включается флагом RELATION_HINT=1 одинаково при обучении и в сервисе: модель,
обученная без строки связи, получает прежний промпт.
"""

from __future__ import annotations

import math
import os
import re
from fractions import Fraction

from app.conversions import _measurement
from app.scalar_feedback import _SINGLE

ENABLED = os.environ.get("RELATION_HINT", "0") == "1"

# Множители, за которыми обычно стоит типичная ошибка: забытые ½, 2, 4 и π-подобные
# коэффициенты, приставки единиц (100, 1000, 1024), время (60, 3600), биты и байты (8),
# скорость в км/ч (3,6). Для них допускаем окно, которое даёт округление ответов.
_NICE = [Fraction(n) for n in (2, 3, 4, 5, 6, 8, 9, 10, 12, 16, 20, 24, 25, 27, 30, 32, 36,
                               40, 50, 60, 64, 100, 120, 128, 180, 256, 360, 512, 1000,
                               1024, 3600, 8192, 10_000, 86_400, 100_000, 10**6, 10**9)] \
    + [Fraction(18, 5)]
_BINARY = re.compile(r"[01]{4,}")
# Фразы, по которым ученик восстановит верный ответ из своего: «твой ответ в 2 раза
# меньше», «на 1 больше», «отличается только знаком», «раздели свой ответ на 8».
# В обучающих эталонах ни одна из них не встречается.
_NUM = r"\d+(?:[.,]\d+)?"
_RELATION_RU = re.compile("|".join([
    r"(?:верн|правильн)\w*\s+(?:ответ|значени|результат)",
    rf"ответ\w*[^.?!]{{0,40}}\bв\s+{_NUM}\s+раз",
    rf"ответ\w*[^.?!]{{0,30}}\bна\s+{_NUM}\s+(?:больше|меньше)",
    r"ответ\w*[^.?!]{0,40}только\s+знак",
    r"(?:раздел|умнож|подели|сложи|вычти|прибав)\w*\s+(?:свой|твой|полученн\w*)\s+(?:ответ|результат)",
    rf"(?:свой|твой)\s+(?:ответ|результат)\w*\s+(?:на|в)\s+{_NUM}",
]), re.I)
_RELATION_KK = re.compile("|".join([
    rf"дұрыс\s+(?:жауап|мән|нәтиже)\w*[^.?!]{{0,40}}?{_NUM}\s*есе",
    rf"жауаб\w*[^.?!]{{0,40}}{_NUM}\s*есе",
    rf"жауаб\w*[^.?!]{{0,40}}{_NUM}-?\w*\s*(?:артық|кем)",
    r"жауаб\w*[^.?!]{0,40}тек\s+таңба",
    rf"жауаб\w*[^.?!]{{0,20}}{_NUM}-?\w*\s+(?:бөл|көбейт|қос|азайт)",
]), re.I)


def _value(text: str) -> tuple[Fraction, Fraction, str | None] | None:
    """Значение, половина единицы последнего разряда и единица измерения."""
    text = str(text).strip().replace(" ", " ").replace("−", "-")
    if _BINARY.fullmatch(text) or "/" in text:
        return None  # двоичная запись или дробь: отношение чисел ничего не скажет
    match = _SINGLE.fullmatch(text)
    if not match:
        return None
    try:
        value, half_unit = _measurement(match["number"])
    except (ValueError, AttributeError, ZeroDivisionError):
        return None
    if match["sign"] == "-":
        value = -value
    return value, half_unit, match["unit"]


def _times(n: Fraction) -> str:
    if n.denominator != 1:
        return f"{str(float(n)).replace('.', ',')} раза"
    k = n.numerator
    if 11 <= k % 100 <= 14 or k % 10 not in (2, 3, 4):
        return f"{k} раз"
    return f"{k} раза"


def relation(correct: str, student: str) -> str | None:
    """Одна фраза о том, как ответ ученика связан с верным, или None."""
    c, s = _value(correct), _value(student)
    if c is None or s is None or c[2] != s[2]:
        return None
    (cv, cu, _), (sv, su, _) = c, s
    if cv == 0 or sv == 0 or abs(sv - cv) < cu + su:
        return None  # совпадают с точностью до округления записи
    if abs(sv + cv) <= cu + su:
        return "ответ ученика отличается от верного только знаком"
    if (sv > 0) != (cv > 0):
        return "ответ ученика другого знака, чем верный"
    more = abs(sv) > abs(cv)
    word = "больше" if more else "меньше"
    integers = cu == su == Fraction(1, 2)
    if integers and abs(sv - cv) <= 2:
        return f"ответ ученика на {abs(sv - cv)} {word} верного"  # граница диапазона, лишний шаг
    big, small = (abs(sv), abs(cv)) if more else (abs(cv), abs(sv))
    big_u, small_u = (su, cu) if more else (cu, su)
    if small <= small_u:
        return f"ответ ученика {word} верного"
    lo, hi = (big - big_u) / (small + small_u), (big + big_u) / (small - small_u)
    ratio = big / small
    if ratio in _NICE or (ratio.denominator == 1 and ratio <= 10**9):
        return f"ответ ученика ровно в {_times(ratio)} {word} верного"  # отношение записанных чисел точное
    if ratio < Fraction(101, 100):
        if not integers and abs(sv - cv) <= 10 * max(cu, su):
            return "ответ ученика очень близок к верному, но не совпадает с ним"  # округление
        return f"ответ ученика {word} верного"
    nice = [n for n in _NICE if lo <= n <= hi]
    if nice and hi / lo <= Fraction(105, 100):
        factor = min(nice, key=lambda n: abs(n - ratio))
        return f"ответ ученика ровно в {_times(factor)} {word} верного"
    whole = range(max(2, math.ceil(lo)), math.floor(hi) + 1)
    if len(whole) == 1 and hi - lo < Fraction(1, 10):
        return f"ответ ученика ровно в {_times(Fraction(whole[0]))} {word} верного"
    return f"ответ ученика {word} верного"


def prompt_line(row: dict, student_right: bool) -> str:
    """Строка для промпта или пустая строка (флаг выключен, ученик прав, связи нет)."""
    if not ENABLED or student_right:
        return ""
    found = relation(row.get("correct_answer", ""), row.get("student_answer", ""))
    return f"\nСравнение ответов: {found}." if found else ""


def mentions_relation(text: str) -> bool:
    """Фрагмент пересказывает ученику связь с верным ответом — это раскрыло бы ответ."""
    return bool(_RELATION_RU.search(text) or _RELATION_KK.search(text))
