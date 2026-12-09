"""Проверяемые варианты формулировок. Числа и выражения подставляются из исходной задачи."""

from __future__ import annotations

import math
import re
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from fractions import Fraction
from functools import lru_cache
from string import Formatter
from typing import Callable


@dataclass(frozen=True)
class Rule:
    # Для каждого языка: оригинальная форма, две новые формы.
    ru: tuple[str, str, str]
    kk: tuple[str, str, str]
    solve: Callable
    digits: int | None = None   # None: точная дробь, целое или символический ответ.

    def rewrite(self, row, variant):
        source, *targets = getattr(self, row["language"])
        match = pattern(source).fullmatch(row["task"])
        if not match:
            return None
        raw = match.groupdict()
        operands = {k: parse_operand(v) for k, v in raw.items()}
        try:
            result = self.solve(**operands)
        except (ArithmeticError, ValueError, KeyError, TypeError):
            return None
        if not matches_gold(result, row["correct_answer"], self.digits):
            return None
        return targets[variant].format_map(raw)


@lru_cache(maxsize=None)
def pattern(template):
    pieces = []
    for literal, field, _, _ in Formatter().parse(template):
        pieces.append(re.escape(literal))
        if field is not None:
            pieces.append(f"(?P<{field}>.+?)")
    return re.compile("".join(pieces))


def parse_operand(value):
    clean = value.replace("−", "-").replace(",", ".")
    if re.fullmatch(r"-?[0-9]+", clean):
        return int(clean)
    if re.fullmatch(r"-?[0-9]+\.[0-9]+", clean):
        return float(clean)
    return value


def matches_gold(result, gold, digits):
    if result is None:
        return False
    clean = gold.replace("−", "-").replace(",", ".")
    if isinstance(result, str):
        return result == gold
    if digits is None:
        try:
            return Fraction(result) == Fraction(clean)
        except (TypeError, ValueError, ZeroDivisionError):
            return False
    try:
        quantum = Decimal(1).scaleb(-digits)
        # В данных встречаются разные соглашения для точной половины. Принимаем
        # только результат round-to-nearest по Decimal, ties-to-even.
        return Decimal(str(float(result))).quantize(quantum) == Decimal(clean)
    except (InvalidOperation, OverflowError):
        return False


def _affine(expr):
    m = re.fullmatch(r"(\d*)x(?: ([+−]) (\d+))?", expr)
    if not m:
        raise ValueError(expr)
    slope = int(m[1] or 1)
    shift = int(m[3] or 0) * (-1 if m[2] == "−" else 1)
    return slope, shift


def derivative(expr, power, at):
    slope, shift = _affine(expr)
    return power * slope * (slope * at + shift) ** (power - 1)


def limit(fn, a, b):
    if fn not in ("sin", "tg"):
        raise ValueError(fn)
    return Fraction(a, b)


def integral(top, term, power):
    slope, shift = _affine(term)
    if shift:
        raise ValueError(term)
    return Fraction(slope * top ** (power + 1), power + 1)


def exp_integral(top, exponent):
    k, b = _affine(exponent.removeprefix("−"))
    if exponent.startswith("−"):
        k = -k
    if b:
        raise ValueError(exponent)
    return (math.exp(k * top) * (k * top - 1) + 1) / k**2


def roots(x1, x2, exponent):
    a, b = _affine(x1), _affine(x2)
    if a[0] != 1 or b[0] != 1:
        raise ValueError("ожидаются одночлены с коэффициентом 1")
    discr = (a[1] - b[1])**2 + 4 * 2**exponent
    # Второй корень нарушает ОДЗ хотя бы одного логарифма.
    return Fraction(-a[1] - b[1] + math.isqrt(discr), 2) if math.isqrt(discr)**2 == discr else None


def log_interval(arg, exponent):
    a, b = _affine(arg)
    if a != 1 or exponent > 0:
        raise ValueError(arg)
    return f"({-b}; {2**(-exponent)-b})".replace("-", "−")


def sine_roots(freq, interval):
    edges = {"0": 0, "π": 1, "−π": -1, "2π": 2, "3π": 3}
    low, high = (edges[x] for x in interval.split("; "))
    return freq * (high - low) + 1


def bernoulli(p, n, k):
    p = Fraction(p)
    return math.comb(n, k) * p**k * (1 - p)**(n-k)
