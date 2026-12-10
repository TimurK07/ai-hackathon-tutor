"""Синтетика по математике, модуль D: 8 новых тем (старшая школа и 1 курс вуза).

Производная частного, наибольшее и наименьшее значение функции на отрезке, определённый
интеграл методом подстановки, умножение комплексных чисел, произведение матриц 2×2,
скалярное произведение векторов в координатах, геометрическая вероятность, предел отношения
многочленов при неопределённости 0/0.

У каждой темы ровно две типичные ошибки. Верный ответ и ответ ученика, допустившего ошибку,
код считает по одним и тем же параметрам; если другая ошибка темы на тех же параметрах даёт
тот же ответ, запись перегенерируется. Эталон репетитора — шаблон на русском и казахском:
в нём есть формулы, числа из условия и промежуточные величины, но нет верного ответа.
"""

from __future__ import annotations

import math
import random

from train.synth.common import (MINUS, SCHOOL, UNI, Fraction, Topic, generate_topics, num,
                                pick)
from app.leak import is_same_answer, reveals_result  # путь к корню проекта уже добавлен в common

SUBJECT = "math"

_SUB = str.maketrans("0123456789-−", "₀₁₂₃₄₅₆₇₈₉₋₋")
_SUP = str.maketrans("0123456789-−", "⁰¹²³⁴⁵⁶⁷⁸⁹⁻⁻")

RU_FR = "Ответ запишите обыкновенной дробью или целым числом."
KK_FR = "Жауабын жай бөлшек немесе бүтін сан түрінде жазыңыз."
RU_DEC = "Если ответ нецелый, округлите его до сотых."
KK_DEC = "Жауабы бүтін сан болмаса, жүздікке дейін дөңгелектеңіз."
RU_ROUND = "Ответ округлите до сотых."
KK_ROUND = "Жауабын жүздікке дейін дөңгелектеңіз."


# ----------------------------------------------------------------------------- утилиты

def sub(n) -> str:
    """Нижний индекс: 0 -> '₀' (нижний предел интеграла, индексы элементов матрицы)."""
    return str(n).translate(_SUB)


def sup(n) -> str:
    """Числовой показатель степени: 3 -> '³'."""
    return str(n).translate(_SUP)


def fr(x) -> str:
    """Целое число или обыкновенная дробь: Fraction(−5, 2) -> '−5/2'."""
    x = Fraction(x)
    body = str(abs(x.numerator)) if x.denominator == 1 else f"{abs(x.numerator)}/{x.denominator}"
    return MINUS + body if x < 0 else body


def clean(x, nd: int = 2) -> bool:
    """Число записывается конечной десятичной дробью не более чем с nd знаками."""
    return (Fraction(x) * 10 ** nd).denominator == 1


def nice(x) -> str:
    """Число для текста: целое или конечная десятичная дробь, иначе обыкновенная дробь."""
    return num(x) if clean(x) else fr(x)


def par(x) -> str:
    """Отрицательное число — в скобках: −3 -> '(−3)'."""
    s = nice(x)
    return f"({s})" if x < 0 else s


def nz(rng: random.Random, lo: int, hi: int) -> int:
    """Случайное ненулевое целое из [lo; hi]."""
    return rng.choice([v for v in range(lo, hi + 1) if v != 0])


def poly(terms) -> str:
    """Многочлен из пар (коэффициент, моном): [(2, 'x²'), (−1, 'x'), (5, '')] -> '2x² − x + 5'."""
    out = ""
    for c, m in terms:
        if c == 0:
            continue
        a = abs(c)
        body = m if (a == 1 and m) else f"{nice(a)}{m}"
        if not out:
            out = (MINUS if c < 0 else "") + body
        else:
            out += (f" {MINUS} " if c < 0 else " + ") + body
    return out or "0"


_MON = ("", "x", "x²", "x³")


def pstr(cs) -> str:
    """Многочлен по коэффициентам [c0, c1, c2, …] (от младшей степени к старшей)."""
    return poly([(cs[k], _MON[k]) for k in range(len(cs) - 1, -1, -1)])


def peval(cs, x):
    return sum(c * x ** k for k, c in enumerate(cs))


def pder(cs):
    return [k * cs[k] for k in range(1, len(cs))] or [0]


def wrap(cs) -> str:
    """Многочлен как числитель или знаменатель дроби: в скобках, если в нём больше одного
    слагаемого или минус."""
    s = pstr(cs)
    return s if sum(1 for c in cs if c) == 1 and not s.startswith(MINUS) else f"({s})"


def lin(r) -> str:
    """Множитель с корнем r: 3 -> '(x − 3)', −2 -> '(x + 2)', 0 -> 'x'."""
    if r == 0:
        return "x"
    return f"(x {MINUS} {nice(r)})" if r > 0 else f"(x + {nice(-r)})"


def lead(c) -> str:
    """Старший коэффициент перед скобками: 1 -> '', −1 -> '−', 3 -> '3'."""
    return "" if c == 1 else MINUS if c == -1 else nice(c)


class DistinctTopic(Topic):
    """Ответ ученика должен однозначно указывать на ошибку.

    Подклассы задают mistake(p, err); если другая типичная ошибка темы на тех же параметрах
    даёт тот же ответ, wrong() возвращает None, и topic_rows перегенерирует запись.
    """

    def mistake(self, p, err):
        raise NotImplementedError

    def safe(self, p, lang, *variants: str) -> str:
        """Первый вариант текста без числа, совпадающего с верным ответом.

        Сервис отбрасывает такие фрагменты и тогда, когда ученик прав, поэтому эталон верной
        записи с конкретными числами заменяется общей формулировкой (последний вариант).
        """
        correct, task = self.fmt(self.answer(p)), self.task(p, lang)
        return next((v for v in variants if not reveals_result(v, correct, task)), variants[-1])

    def wrong(self, p, err):
        w = self.mistake(p, err)
        if w is None:
            return None
        for other in self.errors:
            o = self.mistake(p, other) if other != err else None
            if o is not None and is_same_answer(self.fmt(o), self.fmt(w)):
                return None
        return w


# -------------------------------------------------------------- 1. производная частного

class QuotientDerivative(DistinctTopic):
    """f = u/v: (ax + b)/(cx + d), трёхчлен/(cx + d) или (ax + b)/(x² + mx + k); спрашивается f′(x₀)."""

    name = "производная частного"
    level = SCHOOL
    errors = ("quotient_plus_sign", "quotient_no_square")

    def params(self, rng):
        fam = pick(rng, "ll", "ll", "ql", "lq")
        if fam == "ll":
            u, v = [rng.randint(-9, 9), nz(rng, -6, 6)], [nz(rng, -9, 9), nz(rng, -4, 4)]
        elif fam == "ql":
            u = [rng.randint(-8, 8), rng.randint(-6, 6), pick(rng, 1, 1, -1, 2)]
            v = [nz(rng, -6, 6), pick(rng, 1, 1, -1, 2, 3)]
        else:
            u = [rng.randint(-8, 8), nz(rng, -5, 5)]
            v = [rng.randint(1, 9), pick(rng, 0, 0, -2, -1, 1, 2), 1]
        return {"fam": fam, "u": u, "v": v, "x0": rng.randint(-3, 3),
                "fmt": pick(rng, "fr", "dec"), "w": rng.randrange(3)}

    @staticmethod
    def vals(p):
        """u(x₀), u′(x₀), v(x₀), v′(x₀)."""
        u, v, x = p["u"], p["v"], p["x0"]
        return peval(u, x), peval(pder(u), x), peval(v, x), peval(pder(v), x)

    @staticmethod
    def out(p, x, exact: bool = False):
        x = Fraction(x)
        if p["fmt"] == "dec":
            if exact and not clean(x):
                return None  # верный ответ в десятичном формате — только точный
            return num(x, 2)
        return fr(x) if x.denominator <= 100 else None

    def answer(self, p):
        u, v = p["u"], p["v"]
        if p["fam"] == "ll" and u[1] * v[0] == u[0] * v[1]:
            return None  # дробь сокращается до постоянной
        u0, du0, v0, dv0 = self.vals(p)
        if v0 == 0:
            return None
        d = Fraction(du0 * v0 - u0 * dv0, v0 * v0)
        if d == 0 or abs(d) > 40:
            return None
        return self.out(p, d, exact=True)

    def mistake(self, p, err):
        u0, du0, v0, dv0 = self.vals(p)
        if v0 == 0:
            return None
        if err == "quotient_plus_sign":  # u′v + uv′ — «плюс», как в производной произведения
            if u0 * dv0 == 0:
                return None
            w = Fraction(du0 * v0 + u0 * dv0, v0 * v0)
        else:  # (u′v − uv′)/v — знаменатель не возведён в квадрат
            if abs(v0) < 2:
                return None
            w = Fraction(du0 * v0 - u0 * dv0, v0)
        return self.out(p, w) if abs(w) <= 300 else None

    @staticmethod
    def func(p) -> str:
        return f"{wrap(p['u'])}/{wrap(p['v'])}"

    def task(self, p, lang):
        f, x0 = self.func(p), num(p["x0"])
        if lang == "ru":
            s = (f"Найдите f′({x0}), если f(x) = {f}.",
                 f"Вычислите значение производной функции f(x) = {f} в точке x₀ = {x0}.",
                 f"Найдите значение производной функции y = {f} при x = {x0}.")[p["w"]]
            return f"{s} {RU_FR if p['fmt'] == 'fr' else RU_DEC}"
        s = (f"Егер f(x) = {f} болса, f′({x0}) мәнін табыңыз.",
             f"f(x) = {f} функциясының x₀ = {x0} нүктесіндегі туындысының мәнін есептеңіз.",
             f"x = {x0} болғанда y = {f} функциясының туындысы неге тең?")[p["w"]]
        return f"{s} {KK_FR if p['fmt'] == 'fr' else KK_DEC}"

    def texts(self, p, lang, err):
        u, v = p["u"], p["v"]
        U, V, dU, dV = pstr(u), pstr(v), pstr(pder(u)), pstr(pder(v))
        v0 = self.vals(p)[2]
        X, V0, SQ = num(p["x0"]), num(v0), num(v0 * v0)
        frac, ll = p["fmt"] == "fr", p["fam"] == "ll"
        if lang == "ru":
            if err == "":
                return ("Верно: ты применил формулу производной частного (u/v)′ = (u′·v − u·v′)/v² и "
                        "подставил x₀ в найденную производную.",
                        ["В числителе из u′·v вычитается u·v′: из-за знака «минус» порядок слагаемых важен",
                         "Для дроби (ax + b)/(cx + d) формула сразу даёт f′(x) = (ad − bc)/(cx + d)²" if ll
                         else "Знаменатель производной — квадрат исходного знаменателя, раскрывать его не нужно"],
                        "Как найти производную функции tg x = sin x/cos x по формуле производной частного?")
            if err == "quotient_plus_sign":
                return ("Ты поставил в числителе «плюс», как в производной произведения, а в формуле "
                        "производной частного (u/v)′ = (u′·v − u·v′)/v² второе произведение вычитается "
                        "из первого.",
                        [f"Обозначь u = {U}, v = {V}; тогда u′ = {dU}, v′ = {dV}",
                         f"Найди значение числителя u′·v − u·v′ при x = {X}: из первого произведения вычти "
                         f"второе",
                         f"Раздели полученное число на v², где v({X}) = {V0}"
                         + (", и сократи дробь" if frac else "")],
                        "Примени свою формулу к функции x/x, которая равна 1 при x ≠ 0: получится ли нуль — "
                        "производная постоянной?")
            return ("Ты верно нашёл числитель u′·v − u·v′, но разделил его на v, а не на v²: в формуле "
                    "производной частного знаменатель возводится в квадрат.",
                    ["Формула производной частного: (u/v)′ = (u′·v − u·v′)/v²",
                     f"При x = {X} знаменатель равен v({X}) = {V0}, значит, делить нужно на {par(v0)}² = {SQ}",
                     "Раздели значение числителя на это число"
                     + (" и сократи дробь" if frac else " и округли результат до сотых")],
                    "Найди по своей формуле производную функции 1/x: получится ли известный результат −1/x²?")
        if err == "":
            return ("Дұрыс: сен бөліндінің туындысының (u/v)′ = (u′·v − u·v′)/v² формуласын қолданып, "
                    "x₀ мәнін табылған туындыға қойдың.",
                    ["Алымда u′·v көбейтіндісінен u·v′ азайтылады: «минус» таңбасы болғандықтан, "
                     "қосылғыштардың реті маңызды",
                     "(ax + b)/(cx + d) бөлшегі үшін формула бірден f′(x) = (ad − bc)/(cx + d)² береді" if ll
                     else "Туындының бөлімі — бастапқы бөлімнің квадраты, оны жақша ашып жазудың қажеті жоқ"],
                    "tg x = sin x/cos x функциясының туындысын бөліндінің туындысы формуласымен қалай "
                    "табасың?")
        if err == "quotient_plus_sign":
            return ("Сен алымда көбейтіндінің туындысындағыдай «плюс» таңбасын қойдың, ал бөліндінің "
                    "туындысының (u/v)′ = (u′·v − u·v′)/v² формуласында екінші көбейтінді біріншісінен "
                    "азайтылады.",
                    [f"Белгіле: u = {U}, v = {V}; сонда u′ = {dU}, v′ = {dV}",
                     f"x = {X} болғанда u′·v − u·v′ алымының мәнін тап: бірінші көбейтіндіден екіншісін "
                     f"азайт",
                     f"Шыққан санды v² санына бөл, мұндағы v({X}) = {V0}"
                     + (", сосын бөлшекті қысқарт" if frac else "")],
                    "x/x функциясы x ≠ 0 болғанда 1-ге тең. Сенің формулаң бойынша оның туындысы нөлге "
                    "тең бола ма?")
        return ("Сен u′·v − u·v′ алымын дұрыс таптың, бірақ оны бөлімнің квадратына емес, бөлімнің "
                "өзіне бөлдің: бөліндінің туындысының формуласында бөлім квадратқа шығарылады.",
                ["Бөліндінің туындысының формуласы: (u/v)′ = (u′·v − u·v′)/v²",
                 f"x = {X} болғанда бөлімнің мәні v({X}) = {V0}, демек, {par(v0)}² = {SQ} санына бөлу керек",
                 "Алымның мәнін осы санға бөл"
                 + (" де, бөлшекті қысқарт" if frac else " де, нәтижені жүздікке дейін дөңгелекте")],
                "Өз формулаңмен 1/x функциясының туындысын тап: белгілі −1/x² нәтижесі шыға ма?")


# ------------------------------------- 2. наибольшее и наименьшее значение функции на отрезке

class SegmentExtremes(DistinctTopic):
    """Кубическая функция с целыми критическими точками или парабола на отрезке [L; R]."""

    name = "наибольшее и наименьшее значение функции на отрезке"
    level = SCHOOL
    nd = 0
    errors = ("endpoints_ignored", "outside_critical_point")

    _RU = {"max": ("наибольшее", "максимума"), "min": ("наименьшее", "минимума")}
    _KK = {"max": ("ең үлкен", "ең үлкенін", "максимум"),
           "min": ("ең кіші", "ең кішісін", "минимум")}

    def params(self, rng):
        lo = rng.randint(-5, 3)
        p = {"ask": pick(rng, "max", "min"), "L": lo, "R": lo + rng.randint(2, 6),
             "w": rng.randrange(3)}
        if rng.random() < 0.75:  # f′(x) = 3a(x − r₁)(x − r₂)
            a = pick(rng, 1, 1, 2, -1, -2)
            r1, r2 = sorted(rng.sample(range(-4, 5), 2))
            s = 3 * a * (r1 + r2)
            p.update(cubic=True, a=a, crit=[r1, r2], ok=s % 2 == 0,
                     co=[rng.randint(-10, 10), 3 * a * r1 * r2, -s // 2, a])
        else:  # f(x) = a(x − xv)² + const
            a, xv = pick(rng, 1, -1, 2, -2), rng.randint(-4, 4)
            p.update(cubic=False, a=a, crit=[xv], ok=True, co=[rng.randint(-10, 10), -2 * a * xv, a])
        return p

    @staticmethod
    def f(p, x):
        return peval(p["co"], x)

    @staticmethod
    def kind(p, r) -> str:
        """Тип критической точки: локальный максимум или минимум."""
        if p["cubic"]:
            top = p["crit"][0] if p["a"] > 0 else p["crit"][1]
            return "max" if r == top else "min"
        return "max" if p["a"] < 0 else "min"

    @staticmethod
    def inside(p):
        return [r for r in p["crit"] if p["L"] < r < p["R"]]

    @staticmethod
    def outside(p):
        return [r for r in p["crit"] if r < p["L"] or r > p["R"]]

    def best(self, p, xs):
        vals = [self.f(p, x) for x in xs]
        return max(vals) if p["ask"] == "max" else min(vals)

    def answer(self, p):
        L, R, crit = p["L"], p["R"], p["crit"]
        if not p["ok"] or L in crit or R in crit:
            return None
        if min(max(L - r, 0, r - R) for r in crit) > 2:
            return None  # критические точки далеко от отрезка — задача вырождается
        if any(abs(self.f(p, x)) > 150 for x in [L, R] + crit):
            return None
        return self.best(p, [L, R] + self.inside(p))

    def mistake(self, p, err):
        if err == "endpoints_ignored":  # взял значение в точке экстремума, концы не сравнил
            pts = [r for r in self.inside(p) if self.kind(p, r) == p["ask"]]
            return self.f(p, pts[0]) if pts else None
        out = self.outside(p)  # учёл критическую точку вне отрезка
        if not out:
            return None
        return self.best(p, [p["L"], p["R"]] + self.inside(p) + out)

    def task(self, p, lang):
        F, seg = pstr(p["co"]), f"[{num(p['L'])}; {num(p['R'])}]"
        if lang == "ru":
            word = self._RU[p["ask"]][0]
            return (f"Найдите {word} значение функции f(x) = {F} на отрезке {seg}.",
                    f"Найдите {word} значение функции y = {F} на отрезке {seg}.",
                    f"Какое {word} значение принимает функция f(x) = {F} на отрезке {seg}?")[p["w"]]
        word = self._KK[p["ask"]][0]
        return (f"f(x) = {F} функциясының {seg} кесіндісіндегі {word} мәнін табыңыз.",
                f"y = {F} функциясының {seg} кесіндісіндегі {word} мәнін табыңыз.",
                f"f(x) = {F} функциясы {seg} кесіндісінде қандай {word} мән қабылдайды?")[p["w"]]

    def texts(self, p, lang, err):
        L, R, ask, crit = p["L"], p["R"], p["ask"], p["crit"]
        dF, seg = pstr(pder(p["co"])), f"[{num(L)}; {num(R)}]"
        inside = self.inside(p)
        xc = next((r for r in inside if self.kind(p, r) == ask), None)
        out = self.outside(p)
        xo = None
        if out:
            vals = {r: self.f(p, r) for r in out}
            xo = max(out, key=vals.get) if ask == "max" else min(out, key=vals.get)
        ans = self.answer(p)
        ex_seg = next(s for s, nums in (("[−1; 3]", (-1, 3)), ("[−2; 5]", (-2, 5)), ("[−3; 1]", (-3, 1)))
                      if ans not in nums)
        ex_f = "x²" if ask == "max" else "−x²"
        xs = [f"x = {num(r)}" for r in crit]
        outs = [f"x = {num(r)}" for r in out]
        if lang == "ru":
            word, ext = self._RU[ask]
            roots = " и ".join(xs)
            off = f"{' и '.join(outs)} в него {'не входит' if len(outs) == 1 else 'не входят'}"
            if err == "":
                return ("Верно: ты нашёл критические точки, оставил только те, что лежат на отрезке, и "
                        "сравнил значения функции в них и на концах отрезка.",
                        ["Наибольшее и наименьшее значения непрерывной функции на отрезке достигаются либо "
                         "в критических точках внутри отрезка, либо на его концах",
                         "Критические точки, не принадлежащие отрезку, в сравнение не включают"],
                        "Как найти наибольшее значение функции на отрезке, если на этом отрезке она "
                        "возрастает?")
            if err == "endpoints_ignored":
                where = (f"обе точки лежат на отрезке {seg}" if len(inside) == 2 else
                         f"на отрезке {seg} лежит только x = {num(xc)}")
                return (f"Ты нашёл значение функции только в точке {ext} x = {num(xc)} и не сравнил его со "
                        f"значениями на концах отрезка, а {word} значение на отрезке может достигаться и на "
                        f"его конце.",
                        [f"Производная f′(x) = {dF} обращается в нуль при {roots}; {where}",
                         f"Вычисли значения функции на концах отрезка: f({num(L)}) и f({num(R)})",
                         f"Сравни f({num(xc)}) = {num(self.f(p, xc))} с этими значениями и выбери {word}"],
                        f"Где функция y = {ex_f} принимает {word} значение на отрезке {ex_seg}: в "
                        f"критической точке или на конце отрезка?")
            rest = (f"Сравни значения функции в точке x = {num(inside[0])} и на концах отрезка и выбери {word}"
                    if inside else f"Сравни значения функции на концах отрезка и выбери {word}")
            return (f"Ты учёл критическую точку x = {num(xo)}, но она не принадлежит отрезку {seg}: значение "
                    f"функции в ней в сравнение не входит.",
                    [f"Производная f′(x) = {dF} обращается в нуль при {roots}",
                     f"Оставь только точки, лежащие на отрезке {seg}: {off}"
                     + (f", а x = {num(inside[0])} входит" if inside else ""),
                     rest],
                    f"Принадлежит ли точка x = {num(xo)} отрезку {seg}? Какие точки нужно проверять, когда "
                    f"ищешь {word} значение функции на отрезке?")
        word, word_acc, ext = self._KK[ask]
        roots = " және ".join(xs)
        if err == "":
            return ("Дұрыс: сен кризистік нүктелерді тауып, олардың ішінен кесіндіге тиістілерін ғана "
                    "қалдырдың да, функцияның осы нүктелердегі және кесіндінің ұштарындағы мәндерін "
                    "салыстырдың.",
                    ["Кесіндіде үзіліссіз функция ең үлкен және ең кіші мәндерін не кесіндінің ішіндегі "
                     "кризистік нүктелерде, не кесіндінің ұштарында қабылдайды",
                     "Кесіндіге тиісті емес кризистік нүктелер салыстыруға кірмейді"],
                    "Функция кесіндіде өспелі болса, ол ең үлкен мәнін кесіндінің қай нүктесінде "
                    "қабылдайды?")
        if err == "endpoints_ignored":
            where = (f"екі нүкте де {seg} кесіндісінде жатыр" if len(inside) == 2 else
                     f"{seg} кесіндісінде тек x = {num(xc)} нүктесі жатыр")
            return (f"Сен функцияның мәнін тек x = {num(xc)} {ext} нүктесінде таптың да, оны кесіндінің "
                    f"ұштарындағы мәндермен салыстырмадың, ал функцияның кесіндідегі {word} мәні кесіндінің "
                    f"ұшында болуы мүмкін.",
                    [f"f′(x) = {dF} туындысы {roots} болғанда нөлге тең; {where}",
                     f"Кесіндінің ұштарындағы мәндерді есепте: f({num(L)}) және f({num(R)})",
                     f"f({num(xc)}) = {num(self.f(p, xc))} мәнін осы мәндермен салыстырып, {word_acc} таңда"],
                    f"y = {ex_f} функциясы {ex_seg} кесіндісіндегі {word} мәнін қай жерде қабылдайды: "
                    f"кризистік нүктеде ме, әлде кесіндінің ұшында ма?")
        rest = (f"x = {num(inside[0])} нүктесіндегі және кесіндінің ұштарындағы мәндерді салыстырып, "
                f"{word_acc} таңда" if inside else
                f"Кесіндінің ұштарындағы мәндерді салыстырып, {word_acc} таңда")
        return (f"Сен x = {num(xo)} кризистік нүктесін де ескердің, бірақ ол {seg} кесіндісіне тиісті емес: "
                f"ондағы функцияның мәні салыстыруға кірмейді.",
                [f"f′(x) = {dF} туындысы {roots} болғанда нөлге тең",
                 f"Тек {seg} кесіндісінде жатқан нүктелерді қалдыр: {' және '.join(outs)} оған кірмейді"
                 + (f", ал x = {num(inside[0])} кіреді" if inside else ""),
                 rest],
                f"x = {num(xo)} нүктесі {seg} кесіндісіне тиісті ме? Функцияның кесіндідегі {word} мәнін "
                f"іздегенде қандай нүктелерді тексеру керек?")


# ------------------------------------------- 3. определённый интеграл методом подстановки

class SubstitutionIntegral(DistinctTopic):
    """∫ₐᵇ k·x^(m−1)·(x^m + c)ⁿ dx (t = x^m + c) или ∫ₐᵇ k·x·e^(x² + c) dx (t = x² + c)."""

    name = "определённый интеграл методом подстановки"
    level = UNI
    errors = ("limits_not_changed", "lost_constant_factor")

    def params(self, rng):
        fam = pick(rng, "pow", "pow", "pow", "exp")
        a = pick(rng, 0, 0, 1)
        p = {"fam": fam, "a": a, "b": a + pick(rng, 1, 1, 2), "w": rng.randrange(3)}
        if fam == "pow":
            m = pick(rng, 2, 2, 3)
            p.update(m=m, n=pick(rng, 2, 3, 4) if m == 2 else pick(rng, 2, 3),
                     c=pick(rng, -1, 1, 1, 2, 3, 4, 5) if m == 2 else pick(rng, -1, 1, 1, 2),
                     k=pick(rng, 1, 1, 2, 3, 4, 5, 6))
        else:
            p.update(m=2, n=0, c=pick(rng, 0, 0, -1, 1), k=pick(rng, 1, 1, 2, 3, 4))
        return p

    @staticmethod
    def limits(p):
        return p["a"] ** p["m"] + p["c"], p["b"] ** p["m"] + p["c"]

    @staticmethod
    def value(p, coef, lo, hi):
        """coef·(G(hi) − G(lo)), G — первообразная по t."""
        if p["fam"] == "pow":
            n = p["n"]
            return coef * Fraction(hi ** (n + 1) - lo ** (n + 1), n + 1)
        return float(coef) * (math.exp(hi) - math.exp(lo))

    @staticmethod
    def out(p, x):
        if p["fam"] == "pow":
            return fr(x) if Fraction(x).denominator <= 40 else None
        return num(x, 2)

    def answer(self, p):
        ta, tb = self.limits(p)
        x = self.value(p, Fraction(p["k"], p["m"]), ta, tb)
        if x == 0 or abs(x) > (1500 if p["fam"] == "pow" else 500):
            return None
        return self.out(p, x)

    def mistake(self, p, err):
        k, m = p["k"], p["m"]
        if err == "limits_not_changed":  # пределы по x подставлены в первообразную по t
            x = self.value(p, Fraction(k, m), p["a"], p["b"])
        else:  # x dx заменено на dt: потерян множитель 1/m
            if k == m:
                return None
            x = self.value(p, Fraction(k), *self.limits(p))
        return self.out(p, x) if abs(x) <= 5000 else None

    @staticmethod
    def parts(p):
        """Строки: интеграл, замена g, dt, «x dx» с коэффициентом, его запись через dt, множитель
        перед интегралом по t, подынтегральная функция по t, «x» без коэффициента."""
        k, m, c, n = p["k"], p["m"], p["c"], p["n"]
        xp = "x" if m == 2 else "x²"
        kx = xp if k == 1 else f"{k}{xp}"
        base = "x²" if m == 2 else "x³"
        g = base if c == 0 else f"{base} {'+' if c > 0 else MINUS} {abs(c)}"
        if p["fam"] == "pow":
            integrand, tint = f"{kx}·({g}){sup(n)}", f"t{sup(n)}"
        else:
            integrand, tint = f"{kx}·e^({g})", "e^t"
        coef = Fraction(k, m)
        if k == 1:
            xdx_dt = f"dt/{m}"
        elif coef.denominator == 1:
            xdx_dt = "dt" if coef == 1 else f"{coef} dt"
        else:
            xdx_dt = f"({fr(coef)}) dt"
        cstr = "" if coef == 1 else f"{coef}·" if coef.denominator == 1 else f"({fr(coef)})·"
        integral = f"∫{sub(p['a'])}^{p['b']} {integrand} dx"
        dg = "2x dx" if m == 2 else "3x² dx"
        return integral, g, dg, f"{kx} dx", xdx_dt, cstr, tint, xp

    def task(self, p, lang):
        integral = self.parts(p)[0]
        if lang == "ru":
            tail = RU_FR if p["fam"] == "pow" else RU_ROUND
            return (f"Вычислите {integral}. {tail}",
                    f"Вычислите определённый интеграл {integral}, сделав подходящую замену переменной. {tail}",
                    f"Найдите значение интеграла {integral}. {tail}")[p["w"]]
        tail = KK_FR if p["fam"] == "pow" else KK_ROUND
        return (f"Есептеңіз: {integral}. {tail}",
                f"Қолайлы алмастыру жасап, {integral} анықталған интегралын есептеңіз. {tail}",
                f"{integral} интегралының мәнін табыңыз. {tail}")[p["w"]]

    def texts(self, p, lang, err):
        _, g, dg, xdx, xdx_dt, cstr, tint, xp = self.parts(p)
        m, a, b = p["m"], num(p["a"]), num(p["b"])
        ta, tb = (num(t) for t in self.limits(p))
        if lang == "ru":
            if err == "":
                rule = "Множитель из дифференциала dt = g′(x) dx терять нельзя"
                return (f"Верно: ты сделал замену t = {g}, выразил {xdx} через dt и пересчитал пределы "
                        f"интегрирования.",
                        ["В определённом интеграле после замены пределы пересчитывают по формуле t = g(x), и "
                         "возвращаться к переменной x не нужно",
                         self.safe(p, lang, f"{rule}: здесь {xdx} = {xdx_dt}", rule)],
                        "Какую замену удобно сделать в интеграле ∫ cos x·sin³ x dx?")
            if err == "limits_not_changed":
                return (f"Ты сделал замену t = {g}, но оставил прежние пределы интегрирования {a} и {b}: после "
                        f"замены пределы нужно пересчитать для новой переменной t.",
                        [f"Замена t = {g}: dt = {dg}, поэтому {xdx} = {xdx_dt}",
                         f"Пересчитай пределы: при x = {a} получаем t = {ta}, при x = {b} — t = {tb}",
                         f"Вычисли {cstr}∫ {tint} dt с пределами от {ta} до {tb} по формуле Ньютона — "
                         f"Лейбница"],
                        f"Вернись к переменной x: подставь t = {g} в первообразную и вычисли её разность при "
                        f"x = {b} и x = {a}. Совпадает ли результат с твоим?")
            return (f"При замене t = {g} ты заменил {xp} dx на dt, но dt = {dg}, поэтому {xp} dx = dt/{m}: "
                    f"множитель 1/{m} потерян.",
                    [f"Найди дифференциал новой переменной: если t = {g}, то dt = {dg}",
                     f"Вырази подынтегральное выражение через t: {xdx} = {xdx_dt}, поэтому интеграл равен "
                     f"{cstr}∫ {tint} dt",
                     f"Пересчитай пределы (t от {ta} до {tb}) и вычисли интеграл по формуле Ньютона — Лейбница"],
                    "Вернись к переменной x и продифференцируй свою первообразную: получается ли исходная "
                    "подынтегральная функция?")
        if err == "":
            return (f"Дұрыс: сен t = {g} алмастыруын жасап, {xdx} өрнегін dt арқылы өрнектедің және "
                    f"интегралдау шектерін қайта есептедің.",
                    ["Анықталған интегралда айнымалыны алмастырғаннан кейін шектер t = g(x) бойынша қайта "
                     "есептеледі, сондықтан x айнымалысына қайтудың қажеті жоқ",
                     self.safe(p, lang, f"dt = g′(x) dx дифференциалынан шығатын көбейткішті жоғалтуға болмайды: "
                                        f"мұнда {xdx} = {xdx_dt}",
                               "dt = g′(x) dx дифференциалынан шығатын көбейткішті жоғалтуға болмайды")],
                    "∫ cos x·sin³ x dx интегралында қандай алмастыру жасаған ыңғайлы?")
        if err == "limits_not_changed":
            return (f"Сен t = {g} алмастыруын жасадың, бірақ бұрынғы {a} және {b} интегралдау шектерін "
                    f"қалдырдың: алмастырудан кейін шектерді жаңа t айнымалысы үшін қайта есептеу керек.",
                    [f"Алмастыру: t = {g}, сонда dt = {dg}, демек, {xdx} = {xdx_dt}",
                     f"Шектерді қайта есепте: x = {a} болғанда t = {ta}, ал x = {b} болғанда t = {tb}",
                     f"Төменгі шегі {ta}, жоғарғы шегі {tb} болатын {cstr}∫ {tint} dt интегралын Ньютон — "
                     f"Лейбниц формуласымен есепте"],
                    f"x айнымалысына қайт: алғашқы функцияға t = {g} өрнегін қойып, оның x = {b} және x = {a} "
                    f"болғандағы мәндерінің айырмасын тап. Нәтиже сенікімен сәйкес келе ме?")
        return (f"t = {g} алмастыруын жасағанда сен {xp} dx өрнегін dt деп алдың, бірақ dt = {dg}, сондықтан "
                f"{xp} dx = dt/{m}: 1/{m} көбейткіші жоғалып кетті.",
                [f"Жаңа айнымалының дифференциалын тап: t = {g} болса, dt = {dg}",
                 f"Интеграл астындағы өрнекті t арқылы жаз: {xdx} = {xdx_dt}, сонда интеграл "
                 f"{cstr}∫ {tint} dt түріне келеді",
                 f"Шектерді қайта есептеп (t бойынша төменгі шек {ta}, жоғарғы шек {tb}), интегралды Ньютон — "
                 f"Лейбниц формуласымен есепте"],
                "x айнымалысына қайтып, өз алғашқы функцияңды дифференциалда: интеграл астындағы бастапқы "
                "функция шыға ма?")


# ------------------------------------------------------- 4. умножение комплексных чисел

def cnum(a, b) -> str:
    """a + bi: (3, −2) -> '3 − 2i', (−1, 1) -> '−1 + i'."""
    im = "i" if abs(b) == 1 else f"{abs(b)}i"
    return f"{num(a)} {'+' if b > 0 else MINUS} {im}"


def imag(b) -> str:
    """Мнимое слагаемое bi: 1 -> 'i', −1 -> '(−i)', −2 -> '(−2i)' (отрицательное — в скобках)."""
    body = "i" if abs(b) == 1 else f"{abs(b)}i"
    return f"({MINUS}{body})" if b < 0 else body


class ComplexProduct(DistinctTopic):
    """(a + bi)(c + di); спрашивается Re, Im или Re + Im произведения."""

    name = "умножение комплексных чисел"
    level = UNI
    nd = 0
    errors = ("i_squared_plus_one", "componentwise_product")

    _RU = {"re": "действительную часть", "im": "мнимую часть",
           "sum": "сумму действительной и мнимой частей"}
    _KK = {"re": "нақты бөлігін", "im": "жорамал бөлігін",
           "sum": "нақты және жорамал бөліктерінің қосындысын"}

    def params(self, rng):
        return {"a": nz(rng, -7, 7), "b": nz(rng, -7, 7), "c": nz(rng, -7, 7), "d": nz(rng, -7, 7),
                "ask": pick(rng, "re", "re", "im", "im", "sum"), "w": rng.randrange(3)}

    @staticmethod
    def select(p, re, im):
        return {"re": re, "im": im, "sum": re + im}[p["ask"]]

    def answer(self, p):
        a, b, c, d = p["a"], p["b"], p["c"], p["d"]
        x = self.select(p, a * c - b * d, a * d + b * c)
        return x if x != 0 else None

    def mistake(self, p, err):
        a, b, c, d = p["a"], p["b"], p["c"], p["d"]
        if err == "i_squared_plus_one":  # i² = 1: bd прибавлено к действительной части
            return self.select(p, a * c + b * d, a * d + b * c)
        return self.select(p, a * c, b * d)  # «как при сложении»: ac + bd·i

    def task(self, p, lang):
        z1, z2, ask = cnum(p["a"], p["b"]), cnum(p["c"], p["d"]), p["ask"]
        if lang == "ru":
            what = self._RU[ask]
            if ask == "sum":
                return (f"Найдите сумму действительной и мнимой частей произведения комплексных чисел "
                        f"z₁ = {z1} и z₂ = {z2}.",
                        f"Вычислите произведение ({z1})·({z2}). В ответе запишите сумму его действительной и "
                        f"мнимой частей.",
                        f"Даны комплексные числа z₁ = {z1} и z₂ = {z2}. Найдите Re(z₁·z₂) + Im(z₁·z₂).")[p["w"]]
            sym = "Re" if ask == "re" else "Im"
            return (f"Найдите {what} произведения комплексных чисел z₁ = {z1} и z₂ = {z2}.",
                    f"Вычислите произведение ({z1})·({z2}). В ответе запишите его {what}.",
                    f"Даны комплексные числа z₁ = {z1} и z₂ = {z2}. Найдите {sym}(z₁·z₂).")[p["w"]]
        what = self._KK[ask]
        if ask == "sum":
            return (f"z₁ = {z1} және z₂ = {z2} комплекс сандарын көбейтіп, нәтиженің нақты және жорамал "
                    f"бөліктерінің қосындысын табыңыз.",
                    f"({z1})·({z2}) көбейтіндісін есептеп, жауапқа оның нақты және жорамал бөліктерінің "
                    f"қосындысын жазыңыз.",
                    f"z₁ = {z1} және z₂ = {z2} комплекс сандары берілген. Re(z₁·z₂) + Im(z₁·z₂) мәнін "
                    f"табыңыз.")[p["w"]]
        sym = "Re" if ask == "re" else "Im"
        return (f"z₁ = {z1} және z₂ = {z2} комплекс сандарының көбейтіндісінің {what} табыңыз.",
                f"({z1})·({z2}) көбейтіндісін есептеңіз. Жауапқа оның {what} жазыңыз.",
                f"z₁ = {z1} және z₂ = {z2} комплекс сандары берілген. {sym}(z₁·z₂) мәнін табыңыз.")[p["w"]]

    def texts(self, p, lang, err):
        a, b, c, d = p["a"], p["b"], p["c"], p["d"]
        bi, di = imag(b), imag(d)
        expand = f"{num(a)}·{par(c)} + {par(a)}·{di} + {bi}·{par(c)} + {bi}·{di}"
        ii = f"{bi}·{di} = {par(b)}·{par(d)}·i² = {num(-b * d)}"
        if lang == "ru":
            what = self._RU[p["ask"]]
            if err == "":
                return ("Верно: ты раскрыл скобки, умножив каждое слагаемое первого числа на каждое слагаемое "
                        "второго, и учёл, что i² равно минус единице.",
                        ["(a + bi)(c + di) = (ac − bd) + (ad + bc)i",
                         "Мнимая часть числа a + bi — это действительное число b, без множителя i"],
                        "Чему равно произведение (a + bi)(a − bi)? Почему оно всегда действительное?")
            if err == "i_squared_plus_one":
                return (f"Ты считал, что i² = 1, а по определению мнимой единицы i² = −1. Из-за этого "
                        f"слагаемое {bi}·{di} попало в действительную часть с неверным знаком.",
                        [f"Раскрой скобки: {expand}",
                         f"Замени i² на −1: {ii}",
                         f"Сложи слагаемые без i (действительная часть) и отдельно слагаемые с i (мнимая часть) "
                         f"и запиши в ответ {what}"],
                        "По определению i — число, квадрат которого равен −1. Чему тогда равно произведение "
                        "3i·2i?")
            return ("Ты перемножил отдельно действительные части и отдельно мнимые, как при сложении, но при "
                    "умножении каждое слагаемое первой скобки умножается на каждое слагаемое второй.",
                    ["Раскрой скобки, как при умножении двучленов: (a + bi)(c + di) = ac + adi + bci + bdi²",
                     f"Здесь получается: {expand}",
                     f"Замени i² на −1, сгруппируй слагаемые без i и с i и запиши в ответ {what}"],
                    "Вычисли по своему правилу i·i, то есть (0 + 1i)(0 + 1i). Должно получиться −1 — "
                    "получается ли?")
        what = self._KK[p["ask"]]
        if err == "":
            return ("Дұрыс: сен жақшаларды ашып, бірінші санның әр қосылғышын екінші санның әр қосылғышына "
                    "көбейттің және i² минус бірге тең екенін ескердің.",
                    ["(a + bi)(c + di) = (ac − bd) + (ad + bc)i",
                     "a + bi санының жорамал бөлігі — i көбейткішінсіз алынған b нақты саны"],
                    "(a + bi)(a − bi) көбейтіндісі неге тең? Неліктен ол әрқашан нақты сан болады?")
        if err == "i_squared_plus_one":
            return (f"Сен i² = 1 деп есептедің, ал жорамал бірліктің анықтамасы бойынша i² = −1. Сондықтан "
                    f"{bi}·{di} қосылғышы нақты бөлікке қате таңбамен кірді.",
                    [f"Жақшаларды аш: {expand}",
                     f"i² орнына −1 қой: {ii}",
                     f"i жоқ қосылғыштарды (нақты бөлік) және i бар қосылғыштарды (жорамал бөлік) бөлек қосып, "
                     f"жауапқа {what} жаз"],
                    "Анықтама бойынша i — квадраты −1-ге тең сан. Онда 3i·2i көбейтіндісі неге тең?")
        return ("Сен қосудағыдай нақты бөліктерді бөлек, жорамал бөліктерді бөлек көбейттің, ал көбейткенде "
                "бірінші жақшаның әр қосылғышы екінші жақшаның әр қосылғышына көбейтіледі.",
                ["Жақшаларды екімүшелерді көбейткендегідей аш: (a + bi)(c + di) = ac + adi + bci + bdi²",
                 f"Мұнда: {expand}",
                 f"i² орнына −1 қойып, i жоқ және i бар қосылғыштарды бөлек топтастыр да, жауапқа {what} жаз"],
                "Өз ережеңмен i·i көбейтіндісін, яғни (0 + 1i)(0 + 1i) өрнегін есепте. −1 шығуы керек — "
                "шыға ма?")


# ------------------------------------------------------------- 5. произведение матриц 2×2

_ROW_RU = ("первая", "вторая")
_ROW_RU_ACC = ("первую", "вторую")
_ROW_RU_GEN = ("первой", "второй")
_ROW_RU_PREP = ("в первой", "во второй")
_COL_RU = ("первый", "второй")
_COL_RU_PREP = ("в первом", "во втором")
_ORD_KK = ("бірінші", "екінші")


class MatrixProduct(DistinctTopic):
    """C = A·B для матриц 2×2; спрашивается элемент cᵢⱼ или сумма всех элементов C."""

    name = "произведение матриц 2×2"
    level = UNI
    nd = 0
    errors = ("elementwise_product", "row_by_row")

    def params(self, rng):
        def mat():
            return [[rng.randint(-5, 6) for _ in range(2)] for _ in range(2)]

        return {"A": mat(), "B": mat(), "ask": pick(rng, "el", "el", "el", "sum"),
                "i": rng.randrange(2), "j": rng.randrange(2), "w": rng.randrange(3)}

    @staticmethod
    def select(p, M):
        return sum(map(sum, M)) if p["ask"] == "sum" else M[p["i"]][p["j"]]

    def answer(self, p):
        A, B = p["A"], p["B"]
        if any(sum(x == 0 for r in M for x in r) > 1 for M in (A, B)):
            return None
        return self.select(p, [[sum(A[i][k] * B[k][j] for k in range(2)) for j in range(2)]
                               for i in range(2)])

    def mistake(self, p, err):
        A, B = p["A"], p["B"]
        if err == "elementwise_product":  # cᵢⱼ = aᵢⱼ·bᵢⱼ
            M = [[A[i][j] * B[i][j] for j in range(2)] for i in range(2)]
        else:  # строка A на строку B: cᵢⱼ = aᵢ₁·bⱼ₁ + aᵢ₂·bⱼ₂
            M = [[sum(A[i][k] * B[j][k] for k in range(2)) for j in range(2)] for i in range(2)]
        return self.select(p, M)

    @staticmethod
    def br(M) -> str:
        return "[" + "; ".join(", ".join(num(x) for x in r) for r in M) + "]"

    @staticmethod
    def row(M, i) -> str:
        return "(" + ", ".join(num(x) for x in M[i]) + ")"

    @staticmethod
    def col(M, j) -> str:
        return "(" + ", ".join(num(M[i][j]) for i in range(2)) + ")"

    def task(self, p, lang):
        A, B, i, j, row = p["A"], p["B"], p["i"], p["j"], self.row
        cij = f"c{sub(i + 1)}{sub(j + 1)}"
        if lang == "ru":
            rows = (f"Даны матрицы A и B: строки матрицы A — {row(A, 0)} и {row(A, 1)}, строки матрицы B — "
                    f"{row(B, 0)} и {row(B, 1)}.")
            brs = f"Даны матрицы A = {self.br(A)} и B = {self.br(B)} (строки разделены точкой с запятой)."
            if p["ask"] == "sum":
                return (f"{rows} Найдите сумму всех элементов матрицы A·B.",
                        f"{brs} Найдите сумму всех элементов их произведения A·B.",
                        f"{brs} Вычислите произведение A·B и запишите в ответе сумму его элементов.")[p["w"]]
            return (f"{rows} Найдите элемент {cij} матрицы C = A·B ({_ROW_RU[i]} строка, {_COL_RU[j]} столбец).",
                    f"{brs} Найдите элемент матрицы A·B, стоящий {_ROW_RU_PREP[i]} строке и {_COL_RU_PREP[j]} "
                    f"столбце.",
                    f"{brs} Вычислите элемент {cij} произведения A·B ({_ROW_RU[i]} строка, {_COL_RU[j]} "
                    f"столбец).")[p["w"]]
        rows = (f"A және B матрицалары берілген: A матрицасының жолдары — {row(A, 0)} және {row(A, 1)}, "
                f"B матрицасының жолдары — {row(B, 0)} және {row(B, 1)}.")
        brs = (f"A = {self.br(A)} және B = {self.br(B)} матрицалары берілген (жолдар нүктелі үтірмен "
               f"бөлінген).")
        if p["ask"] == "sum":
            return (f"{rows} A·B матрицасының барлық элементтерінің қосындысын табыңыз.",
                    f"{brs} Олардың A·B көбейтіндісінің барлық элементтерінің қосындысын табыңыз.",
                    f"{brs} A·B көбейтіндісін есептеп, жауапқа оның элементтерінің қосындысын жазыңыз.")[p["w"]]
        return (f"{rows} C = A·B матрицасының {cij} элементін табыңыз ({_ORD_KK[i]} жол, {_ORD_KK[j]} баған).",
                f"{brs} A·B матрицасының {_ORD_KK[i]} жол мен {_ORD_KK[j]} бағанның қиылысында тұрған "
                f"элементін табыңыз.",
                f"{brs} A·B көбейтіндісінің {cij} элементін есептеңіз ({_ORD_KK[i]} жол, {_ORD_KK[j]} "
                f"баған).")[p["w"]]

    def texts(self, p, lang, err):
        A, B, i, j, el = p["A"], p["B"], p["i"], p["j"], p["ask"] == "el"
        cij = f"c{sub(i + 1)}{sub(j + 1)}"
        rule = "cᵢⱼ = aᵢ₁·b₁ⱼ + aᵢ₂·b₂ⱼ"
        if lang == "ru":
            if err == "":
                return ((f"Верно: ты умножил {_ROW_RU_ACC[i]} строку матрицы A на {_COL_RU[j]} столбец матрицы "
                         f"B — сложил попарные произведения их элементов." if el else
                         "Верно: ты нашёл все четыре элемента произведения по правилу «строка на столбец» и "
                         "сложил их."),
                        [f"Элемент произведения A·B равен сумме произведений элементов строки A на "
                         f"соответствующие элементы столбца B: {rule}",
                         "Умножение матриц некоммутативно: в общем случае A·B ≠ B·A"],
                        "Совпадёт ли результат, если перемножить эти матрицы в обратном порядке, B·A? Проверь.")
            check_e = ("Чему равно произведение единичной матрицы E = [1, 0; 0, 1] на матрицу B? По правилу "
                       "должна получиться сама B. Что даёт твой способ?")
            if err == "elementwise_product":
                return ("Ты перемножил элементы, стоящие на одинаковых местах, но матрицы так не умножают: "
                        "элемент произведения получается умножением строки первой матрицы на столбец второй.",
                        [f"Правило «строка на столбец»: {rule}",
                         f"Для {cij} возьми {_ROW_RU_ACC[i]} строку A: {self.row(A, i)} — и {_COL_RU[j]} столбец "
                         f"B: {self.col(B, j)}" if el else
                         "Найди по этому правилу все четыре элемента: c₁₁, c₁₂, c₂₁ и c₂₂",
                         "Перемножь их соответствующие элементы и сложи два произведения" if el else
                         "Сложи найденные элементы"],
                        check_e)
            return ("Ты умножал строку матрицы A на строку матрицы B, а по правилу умножения матриц строка "
                    "первой матрицы умножается на столбец второй.",
                    [f"Элемент cᵢⱼ — произведение i-й строки A на j-й столбец B: {rule}",
                     f"{_COL_RU[j].capitalize()} столбец матрицы B — это {self.col(B, j)}: его элементы стоят в "
                     f"разных строках B" if el else
                     f"Столбцы матрицы B — {self.col(B, 0)} и {self.col(B, 1)}: каждый составлен из элементов "
                     f"разных строк B",
                     f"Перемножь попарно элементы {_ROW_RU_GEN[i]} строки A и этого столбца и сложи "
                     f"произведения" if el else
                     "Найди все четыре элемента произведения по правилу «строка на столбец» и сложи их"],
                    "Вычисли своим способом E·M, где E = [1, 0; 0, 1], M = [a, b; c, d]. Должна получиться "
                    "сама M — получается ли?")
        if err == "":
            return ((f"Дұрыс: сен A матрицасының {_ORD_KK[i]} жолын B матрицасының {_ORD_KK[j]} бағанына "
                     f"көбейттің, яғни олардың сәйкес элементтерінің көбейтінділерін қостың." if el else
                     "Дұрыс: сен көбейтіндінің төрт элементін де «жолды бағанға» ережесімен тауып, оларды "
                     "қостың."),
                    [f"A·B көбейтіндісінің элементі A матрицасының жолындағы элементтердің B матрицасының "
                     f"бағанындағы сәйкес элементтерге көбейтінділерінің қосындысына тең: {rule}",
                     "Матрицаларды көбейту коммутативті емес: жалпы жағдайда A·B ≠ B·A"],
                    "Осы матрицаларды кері ретпен, B·A түрінде көбейтсе, нәтиже сәйкес келе ме? Тексеріп көр.")
        if err == "elementwise_product":
            return ("Сен матрицалардың бірдей орында тұрған элементтерін көбейттің, бірақ матрицалар бұлай "
                    "көбейтілмейді: көбейтіндінің элементі бірінші матрицаның жолын екінші матрицаның бағанына "
                    "көбейту арқылы алынады.",
                    [f"«Жолды бағанға» көбейту ережесі: {rule}",
                     f"{cij} үшін A матрицасының {_ORD_KK[i]} жолын {self.row(A, i)} және B матрицасының "
                     f"{_ORD_KK[j]} бағанын {self.col(B, j)} ал" if el else
                     "Осы ереже бойынша төрт элементтің бәрін тап: c₁₁, c₁₂, c₂₁ және c₂₂",
                     "Олардың сәйкес элементтерін көбейтіп, екі көбейтіндіні қос" if el else
                     "Табылған элементтерді қос"],
                    "E = [1, 0; 0, 1] бірлік матрицасын B матрицасына көбейткенде B матрицасының өзі шығуы "
                    "керек. Сенің тәсілің бойынша солай бола ма?")
        return ("Сен A матрицасының жолын B матрицасының жолына көбейттің, ал матрицаларды көбейту ережесі "
                "бойынша бірінші матрицаның жолы екінші матрицаның бағанына көбейтіледі.",
                [f"cᵢⱼ элементі — A матрицасының i-жолы мен B матрицасының j-бағанының көбейтіндісі: {rule}",
                 f"B матрицасының {_ORD_KK[j]} бағаны — {self.col(B, j)}: оның элементтері B матрицасының әр "
                 f"түрлі жолдарында тұр" if el else
                 f"B матрицасының бағандары — {self.col(B, 0)} және {self.col(B, 1)}: олардың әрқайсысы B "
                 f"матрицасының әр түрлі жолдарындағы элементтерден құралған",
                 f"A матрицасының {_ORD_KK[i]} жолы мен осы бағанның сәйкес элементтерін көбейтіп, "
                 f"көбейтінділерді қос" if el else
                 "Көбейтіндінің төрт элементін де «жолды бағанға» ережесімен тауып, оларды қос"],
                "Өз тәсіліңмен E·M көбейтіндісін есепте, мұндағы E = [1, 0; 0, 1], M = [a, b; c, d]. "
                "M матрицасының өзі шығуы керек — шыға ма?")


# ----------------------------------------- 6. скалярное произведение векторов в координатах

class DotProduct(DistinctTopic):
    """a·b в координатах (2D/3D) или значение параметра, при котором векторы перпендикулярны."""

    name = "скалярное произведение векторов в координатах"
    level = SCHOOL
    errors = ("dot_sign_error", "perp_as_collinear")

    _GEN_KK = {"m": "m-нің", "k": "k-ның"}

    def params(self, rng):
        kind = pick(rng, "dot", "dot", "perp", "perp")
        dim = pick(rng, 2, 3) if kind == "dot" else pick(rng, 2, 2, 3)
        return {"kind": kind, "dim": dim, "a": [rng.randint(-6, 6) for _ in range(dim)],
                "b": [rng.randint(-6, 6) for _ in range(dim)], "pos": rng.randrange(dim),
                "m": pick(rng, "m", "m", "k"), "w": rng.randrange(3)}

    @staticmethod
    def known(p):
        """Номера координат, у которых оба числа даны (в задаче с параметром — кроме параметра)."""
        return [k for k in range(p["dim"]) if p["kind"] == "dot" or k != p["pos"]]

    def base_sum(self, p):
        return sum(p["a"][k] * p["b"][k] for k in self.known(p))

    def sign_k(self, p):
        """Произведение, в котором ученик ошибся в знаке: первое с отрицательным множителем."""
        for k in self.known(p):
            x, y = p["a"][k], p["b"][k]
            if x * y != 0 and (x < 0 or y < 0):
                return k
        return None

    def answer(self, p):
        a, b, kn = p["a"], p["b"], self.known(p)
        if sum(a[k] == 0 for k in kn) > 1 or sum(x == 0 for x in b) > 1:
            return None
        if not any(a[k] < 0 or b[k] < 0 for k in kn):
            return None
        s = self.base_sum(p)
        if p["kind"] == "dot":
            return s if s != 0 and abs(s) <= 80 else None
        q = p["b"][p["pos"]]
        if s == 0 or q == 0:
            return None
        m = Fraction(-s, q)
        return num(m, 2) if clean(m) and abs(m) <= 20 else None

    def mistake(self, p, err):
        s = self.base_sum(p)
        if err == "dot_sign_error":  # знак одного произведения с отрицательным множителем
            k = self.sign_k(p)
            if k is None:
                return None
            s -= 2 * p["a"][k] * p["b"][k]
            if p["kind"] == "dot":
                return s
            return num(Fraction(-s, p["b"][p["pos"]]), 2)
        if p["kind"] != "perp" or p["dim"] != 2:
            return None
        pos, a, b = p["pos"], p["a"], p["b"]
        o = 1 - pos
        if a[o] == 0 or b[o] == 0:
            return None
        return num(Fraction(a[o] * b[pos], b[o]), 2)  # координаты пропорциональны (коллинеарность)

    def vecs(self, p):
        a = [p["m"] if (p["kind"] == "perp" and k == p["pos"]) else num(x) for k, x in enumerate(p["a"])]
        return "; ".join(a), "; ".join(num(x) for x in p["b"])

    def task(self, p, lang):
        A, B = self.vecs(p)
        m = p["m"]
        if lang == "ru":
            if p["kind"] == "dot":
                return (f"Найдите скалярное произведение векторов a({A}) и b({B}).",
                        f"Даны векторы a = ({A}) и b = ({B}). Вычислите их скалярное произведение a·b.",
                        f"Вычислите скалярное произведение векторов a{{{A}}} и b{{{B}}}.")[p["w"]]
            return (f"При каком значении {m} векторы a({A}) и b({B}) перпендикулярны? {RU_DEC}",
                    f"Найдите значение {m}, при котором векторы a = ({A}) и b = ({B}) перпендикулярны. {RU_DEC}",
                    f"Векторы a{{{A}}} и b{{{B}}} перпендикулярны. Найдите {m}. {RU_DEC}")[p["w"]]
        if p["kind"] == "dot":
            return (f"a({A}) және b({B}) векторларының скаляр көбейтіндісін табыңыз.",
                    f"a = ({A}) және b = ({B}) векторлары берілген. Олардың a·b скаляр көбейтіндісін "
                    f"есептеңіз.",
                    f"a{{{A}}} және b{{{B}}} векторларының скаляр көбейтіндісін есептеңіз.")[p["w"]]
        return (f"{self._GEN_KK[m]} қандай мәнінде a({A}) және b({B}) векторлары перпендикуляр болады? {KK_DEC}",
                f"a = ({A}) және b = ({B}) векторлары перпендикуляр болатын {m} мәнін табыңыз. {KK_DEC}",
                f"a{{{A}}} және b{{{B}}} векторлары перпендикуляр. {m} мәнін табыңыз. {KK_DEC}")[p["w"]]

    def texts(self, p, lang, err):
        a, b, m, dot = p["a"], p["b"], p["m"], p["kind"] == "dot"
        formula = "x₁x₂ + y₁y₂" + (" + z₁z₂" if p["dim"] == 3 else "")
        terms = "; ".join(f"{par(x)}·{par(y)}" for x, y in zip(a, b))
        eq = " + ".join(f"{m}·{par(b[k])}" if (not dot and k == p["pos"]) else f"{par(a[k])}·{par(b[k])}"
                        for k in range(p["dim"]))
        k = self.sign_k(p)
        bad = f"{par(a[k])}·{par(b[k])}" if k is not None else ""
        mixed = k is not None and a[k] * b[k] < 0
        if lang == "ru":
            if err == "":
                if dot:
                    return ("Верно: ты перемножил соответствующие координаты векторов и сложил полученные "
                            "произведения.",
                            [f"Скалярное произведение в координатах: a·b = {formula} — это число, а не вектор",
                             "Если a·b = 0, векторы перпендикулярны, а знак скалярного произведения показывает, "
                             "острый угол между ними или тупой"],
                            "Как с помощью скалярного произведения проверить, перпендикулярны ли два вектора?")
                return (f"Верно: ты приравнял скалярное произведение векторов к нулю и решил полученное "
                        f"уравнение относительно {m}.",
                        ["Ненулевые векторы перпендикулярны тогда и только тогда, когда их скалярное "
                         "произведение равно нулю",
                         "Условие коллинеарности другое: координаты коллинеарных векторов пропорциональны"],
                        "Чем условие перпендикулярности векторов отличается от условия их коллинеарности?")
            if err == "dot_sign_error":
                rule = ("произведение чисел разных знаков отрицательно" if mixed else
                        "произведение двух отрицательных чисел положительно")
                return (f"Ты ошибся в знаке произведения {bad}: {rule}.",
                        [f"Скалярное произведение в координатах: a·b = {formula}",
                         f"Выпиши произведения координат по отдельности: {terms}; следи за знаками",
                         "Сложи эти произведения"] if dot else
                        ["Векторы перпендикулярны, если их скалярное произведение равно нулю",
                         f"Составь уравнение {eq} = 0 и аккуратно вычисли каждое произведение со знаком",
                         f"Реши полученное линейное уравнение относительно {m}"],
                        "Какой знак у произведения двух чисел разных знаков? А у произведения двух "
                        "отрицательных чисел?")
            return ("Ты приравнял отношения координат векторов, но это условие коллинеарности, а у "
                    "перпендикулярных векторов скалярное произведение равно нулю.",
                    [f"Условие перпендикулярности: a·b = {formula} = 0; пропорциональность координат означает "
                     f"коллинеарность",
                     f"Составь уравнение: {eq} = 0",
                     f"Реши его относительно {m}"],
                    "Векторы (1; 0) и (0; 1) перпендикулярны. Пропорциональны ли их координаты? Чему равно их "
                    "скалярное произведение?")
        if err == "":
            if dot:
                return ("Дұрыс: сен векторлардың сәйкес координаталарын көбейтіп, шыққан көбейтінділерді "
                        "қостың.",
                        [f"Координаталар арқылы скаляр көбейтінді: a·b = {formula} — бұл вектор емес, сан",
                         "a·b = 0 болса, векторлар перпендикуляр, ал скаляр көбейтіндінің таңбасы олардың "
                         "арасындағы бұрыштың сүйір не доғал екенін көрсетеді"],
                        "Екі вектордың перпендикуляр екенін скаляр көбейтінді арқылы қалай тексересің?")
            return (f"Дұрыс: сен векторлардың скаляр көбейтіндісін нөлге теңестіріп, шыққан теңдеуді {m} "
                    f"бойынша шештің.",
                    ["Нөлдік емес векторлар скаляр көбейтіндісі нөлге тең болғанда және тек сонда ғана "
                     "перпендикуляр болады",
                     "Коллинеарлық шарты басқа: коллинеар векторлардың координаталары пропорционал"],
                    "Векторлардың перпендикулярлық шарты олардың коллинеарлық шартынан немен ерекшеленеді?")
        if err == "dot_sign_error":
            rule = ("таңбалары әртүрлі сандардың көбейтіндісі теріс" if mixed else
                    "екі теріс санның көбейтіндісі оң")
            return (f"Сен {bad} көбейтіндісінің таңбасын қате анықтадың: {rule}.",
                    [f"Координаталар арқылы скаляр көбейтінді: a·b = {formula}",
                     f"Координаталардың көбейтінділерін бөлек жазып ал: {terms}; таңбаларды қадағала",
                     "Осы көбейтінділерді қос"] if dot else
                    ["Скаляр көбейтіндісі нөлге тең болғанда векторлар перпендикуляр болады",
                     f"{eq} = 0 теңдеуін құрып, әр көбейтіндіні таңбасымен мұқият есепте",
                     f"Шыққан сызықтық теңдеуді {m} бойынша шеш"],
                    "Таңбалары әртүрлі екі санның көбейтіндісінің таңбасы қандай? Ал екі теріс санның "
                    "көбейтіндісінікі ше?")
        return ("Сен векторлар координаталарының қатынастарын теңестірдің, бірақ бұл — коллинеарлық шарты, ал "
                "перпендикуляр векторлардың скаляр көбейтіндісі нөлге тең.",
                [f"Перпендикулярлық шарты: a·b = {formula} = 0; координаталардың пропорционалдығы "
                 f"коллинеарлықты білдіреді",
                 f"Теңдеу құр: {eq} = 0",
                 f"Оны {m} бойынша шеш"],
                "(1; 0) және (0; 1) векторлары перпендикуляр. Олардың координаталары пропорционал ма? Скаляр "
                "көбейтіндісі неге тең?")


# ------------------------------------------------------------ 7. геометрическая вероятность

class GeometricProbability(DistinctTopic):
    """Точка на отрезке, в квадрате или в круге; вероятность попасть в часть фигуры."""

    name = "геометрическая вероятность"
    level = SCHOOL
    errors = ("complement_event", "length_instead_of_area")

    def params(self, rng):
        kind = pick(rng, "seg", "seg", "ineq", "square", "circle", "ring", "disk")
        p = {"kind": kind, "w": rng.randrange(2)}
        if kind in ("seg", "ineq"):
            lo = pick(rng, 0, 0, 0, 1, 2, -2, -3, -5)
            hi = lo + pick(rng, 4, 5, 8, 10, 10, 12, 15, 20, 25)
            c = rng.randint(lo, hi - 1)
            Lt = pick(rng, 5, 8, 10, 12, 15, 20, 25, 40, 50)
            p.update(lo=lo, hi=hi, c=c, d=rng.randint(c + 1, hi), gt=rng.random() < 0.5, Lt=Lt,
                     l=rng.randint(1, Lt - 1))
        elif kind == "square":
            A = pick(rng, 4, 5, 8, 10, 10, 20)
            p.update(A=A, a=rng.randint(1, A - 1))
        elif kind in ("circle", "ring"):
            R = pick(rng, 4, 5, 10, 10, 20)
            p.update(R=R, r=rng.randint(1, R - 1))
        else:
            A = pick(rng, 4, 5, 6, 8, 10, 12)
            p.update(A=A, r=rng.randint(1, A // 2))
        return p

    @staticmethod
    def prob(p):
        k = p["kind"]
        if k == "seg":
            if p["w"]:
                return Fraction(p["l"], p["Lt"])
            return Fraction(p["d"] - p["c"], p["hi"] - p["lo"])
        if k == "ineq":
            if not p["lo"] < p["c"] < p["hi"]:
                return None
            part = p["hi"] - p["c"] if p["gt"] else p["c"] - p["lo"]
            return Fraction(part, p["hi"] - p["lo"])
        if k == "square":
            return Fraction(p["a"] ** 2, p["A"] ** 2)
        if k == "circle":
            return Fraction(p["r"] ** 2, p["R"] ** 2)
        if k == "ring":
            return 1 - Fraction(p["r"] ** 2, p["R"] ** 2)
        return math.pi * p["r"] ** 2 / p["A"] ** 2

    def answer(self, p):
        P = self.prob(p)
        if P is None or not 0 < P < 1:
            return None
        if p["kind"] != "disk" and not clean(P):
            return None
        return num(P, 2)

    def mistake(self, p, err):
        P = self.prob(p)
        if P is None:
            return None
        if err == "complement_event":  # вероятность противоположного события
            return num(1 - P, 2)
        k = p["kind"]  # отношение длин вместо отношения площадей
        if k == "square":
            return num(Fraction(p["a"], p["A"]), 2)
        if k == "circle":
            return num(Fraction(p["r"], p["R"]), 2)
        if k == "ring":
            return num(Fraction(p["R"] - p["r"], p["R"]), 2)
        return None

    def task(self, p, lang):
        k, w = p["kind"], p["w"]
        if lang == "ru":
            if k == "seg":
                s = (f"На отрезке [{num(p['lo'])}; {num(p['hi'])}] наугад выбирают точку. Найдите вероятность "
                     f"того, что она окажется на отрезке [{num(p['c'])}; {num(p['d'])}]." if w == 0 else
                     f"Точку наугад бросают на отрезок AB длиной {p['Lt']} см. Внутри него отмечен отрезок CD "
                     f"длиной {p['l']} см. Найдите вероятность того, что точка попадёт на отрезок CD.")
            elif k == "ineq":
                seg, ineq = f"[{num(p['lo'])}; {num(p['hi'])}]", f"x {'>' if p['gt'] else '<'} {num(p['c'])}"
                s = (f"Из отрезка {seg} наугад выбирают число x. Найдите вероятность того, что {ineq}."
                     if w == 0 else
                     f"Число x выбирают наугад на отрезке {seg}. Какова вероятность того, что выполнится "
                     f"неравенство {ineq}?")
            elif k == "square":
                s = (f"В квадрат со стороной {p['A']} см наугад бросают точку. Внутри него нарисован квадрат "
                     f"со стороной {p['a']} см. Найдите вероятность того, что точка попадёт в меньший квадрат."
                     if w == 0 else
                     f"Внутри квадрата со стороной {p['A']} см расположен квадрат со стороной {p['a']} см. В "
                     f"большой квадрат наугад бросают точку. Какова вероятность того, что она попадёт в "
                     f"меньший квадрат?")
            elif k == "circle":
                s = (f"В круг радиусом {p['R']} см наугад бросают точку. Найдите вероятность того, что "
                     f"расстояние от неё до центра круга будет меньше {p['r']} см." if w == 0 else
                     f"В круг радиусом {p['R']} см наугад бросают точку. Найдите вероятность того, что она "
                     f"попадёт в круг радиусом {p['r']} см с тем же центром.")
            elif k == "ring":
                s = (f"В круг радиусом {p['R']} см наугад бросают точку. Найдите вероятность того, что "
                     f"расстояние от неё до центра круга будет больше {p['r']} см." if w == 0 else
                     f"В круг радиусом {p['R']} см наугад бросают точку. Найдите вероятность того, что она "
                     f"попадёт в кольцо между этой окружностью и окружностью радиусом {p['r']} см с тем же "
                     f"центром.")
            else:
                s = (f"Внутри квадрата со стороной {p['A']} см нарисован круг радиусом {p['r']} см. В квадрат "
                     f"наугад бросают точку. Найдите вероятность того, что она попадёт в круг." if w == 0 else
                     f"В квадрат со стороной {p['A']} см наугад бросают точку. Какова вероятность того, что "
                     f"она попадёт в круг радиусом {p['r']} см, целиком лежащий внутри квадрата?")
            return f"{s} {RU_ROUND}"
        if k == "seg":
            s = (f"[{num(p['lo'])}; {num(p['hi'])}] кесіндісінен кездейсоқ нүкте таңдалады. Оның "
                 f"[{num(p['c'])}; {num(p['d'])}] кесіндісіне түсу ықтималдығын табыңыз." if w == 0 else
                 f"Ұзындығы {p['Lt']} см AB кесіндісіне кездейсоқ нүкте лақтырылады. Оның ішінде ұзындығы "
                 f"{p['l']} см CD кесіндісі белгіленген. Нүктенің CD кесіндісіне түсу ықтималдығын табыңыз.")
        elif k == "ineq":
            seg, ineq = f"[{num(p['lo'])}; {num(p['hi'])}]", f"x {'>' if p['gt'] else '<'} {num(p['c'])}"
            s = (f"{seg} кесіндісінен кездейсоқ x саны таңдалады. {ineq} болу ықтималдығын табыңыз."
                 if w == 0 else
                 f"x саны {seg} кесіндісінен кездейсоқ таңдалады. {ineq} теңсіздігінің орындалу ықтималдығы "
                 f"қандай?")
        elif k == "square":
            s = (f"Қабырғасы {p['A']} см шаршыға кездейсоқ нүкте лақтырылады. Оның ішінде қабырғасы {p['a']} см "
                 f"шаршы сызылған. Нүктенің кіші шаршыға түсу ықтималдығын табыңыз." if w == 0 else
                 f"Қабырғасы {p['A']} см шаршының ішінде қабырғасы {p['a']} см шаршы орналасқан. Үлкен "
                 f"шаршыға кездейсоқ нүкте лақтырылады. Оның кіші шаршыға түсу ықтималдығы қандай?")
        elif k == "circle":
            s = (f"Радиусы {p['R']} см дөңгелекке кездейсоқ нүкте лақтырылады. Нүктеден дөңгелектің центріне "
                 f"дейінгі қашықтықтың {p['r']} см-ден кем болу ықтималдығын табыңыз." if w == 0 else
                 f"Радиусы {p['R']} см дөңгелекке кездейсоқ нүкте лақтырылады. Нүктенің онымен центрлес, "
                 f"радиусы {p['r']} см дөңгелекке түсу ықтималдығын табыңыз.")
        elif k == "ring":
            s = (f"Радиусы {p['R']} см дөңгелекке кездейсоқ нүкте лақтырылады. Нүктеден дөңгелектің центріне "
                 f"дейінгі қашықтықтың {p['r']} см-ден артық болу ықтималдығын табыңыз." if w == 0 else
                 f"Радиусы {p['R']} см дөңгелекке кездейсоқ нүкте лақтырылады. Нүктенің осы дөңгелектің "
                 f"шеңбері мен онымен центрлес, радиусы {p['r']} см шеңбердің арасындағы сақинаға түсу "
                 f"ықтималдығын табыңыз.")
        else:
            s = (f"Қабырғасы {p['A']} см шаршының ішінде радиусы {p['r']} см дөңгелек сызылған. Шаршыға "
                 f"кездейсоқ нүкте лақтырылады. Нүктенің дөңгелекке түсу ықтималдығын табыңыз." if w == 0 else
                 f"Қабырғасы {p['A']} см шаршыға кездейсоқ нүкте лақтырылады. Оның шаршының ішінде толық "
                 f"жатқан радиусы {p['r']} см дөңгелекке түсу ықтималдығы қандай?")
        return f"{s} {KK_ROUND}"

    def ru_parts(self, p):
        """(событие, противоположное событие, благоприятная область, её мера, вся область)."""
        k, w = p["kind"], p["w"]
        if k == "seg" and w == 0:
            c, d, lo, hi = (num(p[x]) for x in ("c", "d", "lo", "hi"))
            return (f"точка окажется на отрезке [{c}; {d}]", f"точка окажется вне отрезка [{c}; {d}]",
                    f"отрезок [{c}; {d}]", f"длина отрезка [{c}; {d}] равна {d} − {par(p['c'])}",
                    f"длину всего отрезка [{lo}; {hi}]")
        if k == "seg":
            return ("точка попадёт на отрезок CD", "точка не попадёт на отрезок CD",
                    f"отрезок CD длиной {p['l']} см", f"длина отрезка CD равна {p['l']} см",
                    f"длину всего отрезка AB, то есть {p['Lt']} см")
        if k == "ineq":
            c, lo, hi = num(p["c"]), num(p["lo"]), num(p["hi"])
            if p["gt"]:
                return (f"x > {c}", f"x ≤ {c}", f"отрезок [{c}; {hi}]",
                        f"длина отрезка [{c}; {hi}] равна {hi} − {par(p['c'])}",
                        f"длину всего отрезка [{lo}; {hi}]")
            return (f"x < {c}", f"x ≥ {c}", f"отрезок [{lo}; {c}]",
                    f"длина отрезка [{lo}; {c}] равна {c} − {par(p['lo'])}", f"длину всего отрезка [{lo}; {hi}]")
        if k == "square":
            return ("точка попадёт в меньший квадрат", "точка окажется вне меньшего квадрата",
                    f"меньший квадрат со стороной {p['a']} см", f"площадь меньшего квадрата равна {p['a']}² см²",
                    f"площадь большого квадрата, {p['A']}² см²")
        if k == "circle":
            r, R = p["r"], p["R"]
            ev = (f"расстояние от точки до центра будет меньше {r} см" if w == 0 else
                  f"точка попадёт в круг радиусом {r} см")
            co = (f"это расстояние будет не меньше {r} см" if w == 0 else
                  f"точка окажется вне круга радиусом {r} см")
            return (ev, co, f"круг радиусом {r} см с тем же центром", f"площадь этого круга равна π·{r}²",
                    f"площадь всего круга π·{R}²")
        if k == "ring":
            r, R = p["r"], p["R"]
            ev = (f"расстояние от точки до центра будет больше {r} см" if w == 0 else
                  "точка попадёт в кольцо")
            co = (f"это расстояние будет не больше {r} см" if w == 0 else
                  f"точка попадёт во внутренний круг радиусом {r} см")
            return (ev, co, f"кольцо между окружностями радиусов {r} см и {R} см",
                    f"площадь кольца равна π·{R}² − π·{r}²", f"площадь всего круга π·{R}²")
        return ("точка попадёт в круг", "точка окажется вне круга", f"круг радиусом {p['r']} см",
                f"площадь круга равна π·{p['r']}²", f"площадь квадрата, {p['A']}² см²")

    def kk_parts(self, p):
        k, w = p["kind"], p["w"]
        if k == "seg" and w == 0:
            c, d, lo, hi = (num(p[x]) for x in ("c", "d", "lo", "hi"))
            return (f"нүктенің [{c}; {d}] кесіндісіне түсу", f"нүктенің [{c}; {d}] кесіндісінен тыс қалу",
                    f"[{c}; {d}] кесіндісі",
                    f"[{c}; {d}] кесіндісінің ұзындығы {d} − {par(p['c'])} айырмасына тең",
                    f"бүкіл [{lo}; {hi}] кесіндісінің ұзындығына")
        if k == "seg":
            return ("нүктенің CD кесіндісіне түсу", "нүктенің CD кесіндісіне түспеу",
                    f"ұзындығы {p['l']} см CD кесіндісі", f"CD кесіндісінің ұзындығы {p['l']} см",
                    f"бүкіл AB кесіндісінің ұзындығына, яғни {p['Lt']} см-ге")
        if k == "ineq":
            c, lo, hi = num(p["c"]), num(p["lo"]), num(p["hi"])
            if p["gt"]:
                return (f"x > {c} болу", f"x ≤ {c} болу", f"[{c}; {hi}] кесіндісі",
                        f"[{c}; {hi}] кесіндісінің ұзындығы {hi} − {par(p['c'])} айырмасына тең",
                        f"бүкіл [{lo}; {hi}] кесіндісінің ұзындығына")
            return (f"x < {c} болу", f"x ≥ {c} болу", f"[{lo}; {c}] кесіндісі",
                    f"[{lo}; {c}] кесіндісінің ұзындығы {c} − {par(p['lo'])} айырмасына тең",
                    f"бүкіл [{lo}; {hi}] кесіндісінің ұзындығына")
        if k == "square":
            return ("нүктенің кіші шаршыға түсу", "нүктенің кіші шаршыдан тыс қалу",
                    f"қабырғасы {p['a']} см кіші шаршы", f"кіші шаршының ауданы {p['a']}² см²",
                    f"үлкен шаршының ауданына, яғни {p['A']}² см²-ге")
        if k == "circle":
            r, R = p["r"], p["R"]
            ev = (f"нүктеден центрге дейінгі қашықтықтың {r} см-ден кем болу" if w == 0 else
                  "нүктенің кіші дөңгелекке түсу")
            co = (f"бұл қашықтықтың {r} см-ден кем болмау" if w == 0 else "нүктенің кіші дөңгелектен тыс қалу")
            return (ev, co, f"онымен центрлес, радиусы {r} см дөңгелек", f"кіші дөңгелектің ауданы π·{r}²",
                    f"бүкіл дөңгелектің ауданына, яғни π·{R}² шамасына")
        if k == "ring":
            r, R = p["r"], p["R"]
            ev = (f"нүктеден центрге дейінгі қашықтықтың {r} см-ден артық болу" if w == 0 else
                  "нүктенің сақинаға түсу")
            co = (f"бұл қашықтықтың {r} см-ден артық болмау" if w == 0 else
                  f"нүктенің радиусы {r} см ішкі дөңгелекке түсу")
            return (ev, co, f"радиустары {r} см және {R} см центрлес шеңберлердің арасындағы сақина",
                    f"сақинаның ауданы π·{R}² − π·{r}²", f"бүкіл дөңгелектің ауданына, яғни π·{R}² шамасына")
        return ("нүктенің дөңгелекке түсу", "нүктенің дөңгелектен тыс қалу", f"радиусы {p['r']} см дөңгелек",
                f"дөңгелектің ауданы π·{p['r']}²", f"шаршының ауданына, яғни {p['A']}² см²-ге")

    def texts(self, p, lang, err):
        k = p["kind"]
        line = k in ("seg", "ineq")
        round_ = k in ("circle", "ring")
        if lang == "ru":
            ev, co, region, measure, whole = self.ru_parts(p)
            if err == "":
                check = {"seg": "Изменится ли вероятность, если сдвинуть благоприятный отрезок внутри всего "
                                "отрезка, не меняя его длины? Почему?",
                         "ineq": "Изменится ли вероятность, если сдвинуть благоприятный отрезок внутри всего "
                                 "отрезка, не меняя его длины? Почему?",
                         "square": "Изменится ли вероятность, если стороны обоих квадратов увеличить вдвое? Почему?",
                         "circle": "Изменится ли вероятность, если оба радиуса увеличить вдвое? Почему?",
                         "ring": "Изменится ли вероятность, если оба радиуса увеличить вдвое? Почему?",
                         "disk": "Изменится ли вероятность, если и сторону квадрата, и радиус круга увеличить "
                                 "вдвое? Почему?"}[k]
                return (("Верно: ты нашёл отношение длины благоприятного отрезка к длине всего отрезка." if line
                         else "Верно: ты нашёл отношение площади благоприятной области к площади всей фигуры."),
                        ["Геометрическая вероятность: P = мера благоприятной области / мера всей области",
                         "Для точки на отрезке мерой служит длина, а для точки на плоскости — площадь" if line
                         else "Для точки, брошенной в фигуру на плоскости, мерой служит площадь, а не длина"],
                        check)
            if err == "complement_event":
                return (f"Ты нашёл вероятность противоположного события — того, что {co}, — а спрашивается "
                        f"вероятность того, что {ev}.",
                        [f"Благоприятная область здесь — {region}",
                         f"Найди её меру: {measure}",
                         f"Раздели эту меру на {whole}"],
                        "Чему равна сумма вероятностей события и противоположного ему события? Какое из двух "
                        "событий ты нашёл?")
            diag = {"square": "Ты взял отношение сторон квадратов, а точка бросается в фигуру на плоскости: "
                              "вероятность равна отношению площадей, а не длин.",
                    "circle": "Ты взял отношение радиусов, а точка бросается в круг на плоскости: вероятность "
                              "равна отношению площадей, а не длин.",
                    "ring": "Ты рассуждал так, будто точка выбирается на радиусе, и взял отношение длин, а точка "
                            "бросается в круг: вероятность равна отношению площади кольца к площади круга."}[k]
            areas = {"square": f"Площадь меньшего квадрата равна {p.get('a')}² см², площадь большого — "
                               f"{p.get('A')}² см²",
                     "circle": f"Площадь малого круга равна π·{p.get('r')}², площадь всего круга — π·{p.get('R')}²",
                     "ring": f"Площадь кольца равна π·{p.get('R')}² − π·{p.get('r')}², площадь всего круга — "
                             f"π·{p.get('R')}²"}[k]
            return (diag,
                    ["Для точки, брошенной в фигуру на плоскости, P = S(благоприятной области) / S(всей фигуры)",
                     areas,
                     "Раздели площадь благоприятной области на площадь всей фигуры"
                     + ("; множитель π сократится" if round_ else "")],
                    ("Если радиус круга увеличить вдвое, во сколько раз увеличится его площадь? Учтено ли это "
                     "в твоём решении?" if round_ else
                     "Если сторону квадрата увеличить вдвое, во сколько раз увеличится его площадь? Учтено ли "
                     "это в твоём решении?"))
        ev, co, region, measure, whole = self.kk_parts(p)
        if err == "":
            check = {"seg": "Қолайлы кесіндіні ұзындығын өзгертпей, бүкіл кесіндінің ішінде жылжытса, ықтималдық "
                            "өзгере ме? Неліктен?",
                     "ineq": "Қолайлы кесіндіні ұзындығын өзгертпей, бүкіл кесіндінің ішінде жылжытса, ықтималдық "
                             "өзгере ме? Неліктен?",
                     "square": "Екі шаршының да қабырғаларын екі есе арттырса, ықтималдық өзгере ме? Неліктен?",
                     "circle": "Екі радиусты да екі есе арттырса, ықтималдық өзгере ме? Неліктен?",
                     "ring": "Екі радиусты да екі есе арттырса, ықтималдық өзгере ме? Неліктен?",
                     "disk": "Шаршының қабырғасын да, дөңгелектің радиусын да екі есе арттырса, ықтималдық "
                             "өзгере ме? Неліктен?"}[k]
            return (("Дұрыс: сен қолайлы кесіндінің ұзындығын бүкіл кесіндінің ұзындығына бөлдің." if line else
                     "Дұрыс: сен қолайлы аймақтың ауданын бүкіл фигураның ауданына бөлдің."),
                    ["Геометриялық ықтималдық: P = қолайлы аймақтың өлшемі / бүкіл аймақтың өлшемі",
                     "Кесіндідегі нүкте үшін өлшем — ұзындық, ал жазықтықтағы нүкте үшін — аудан" if line else
                     "Жазықтықтағы фигураға лақтырылған нүкте үшін өлшем ұзындық емес, аудан болады"],
                    check)
        if err == "complement_event":
            return (f"Сен қарама-қарсы оқиғаның, яғни {co} ықтималдығын таптың, ал есепте {ev} ықтималдығы "
                    f"сұралған.",
                    [f"Мұнда қолайлы аймақ — {region}",
                     f"Оның өлшемін тап: {measure}",
                     f"Бұл өлшемді {whole} бөл"],
                    "Оқиға мен оған қарама-қарсы оқиғаның ықтималдықтарының қосындысы неге тең? Сен осы екі "
                    "оқиғаның қайсысының ықтималдығын таптың?")
        diag = {"square": "Сен шаршылардың қабырғаларының қатынасын алдың, ал нүкте жазықтықтағы фигураға "
                          "лақтырылады: ықтималдық ұзындықтардың емес, аудандардың қатынасына тең.",
                "circle": "Сен радиустардың қатынасын алдың, ал нүкте жазықтықтағы дөңгелекке лақтырылады: "
                          "ықтималдық ұзындықтардың емес, аудандардың қатынасына тең.",
                "ring": "Сен нүкте радиустың бойынан таңдалатындай есептеп, ұзындықтардың қатынасын алдың, ал "
                        "нүкте дөңгелекке лақтырылады: ықтималдық сақина ауданының дөңгелек ауданына "
                        "қатынасына тең."}[k]
        areas = {"square": f"Кіші шаршының ауданы {p.get('a')}² см², үлкен шаршының ауданы {p.get('A')}² см²",
                 "circle": f"Кіші дөңгелектің ауданы π·{p.get('r')}², бүкіл дөңгелектің ауданы π·{p.get('R')}²",
                 "ring": f"Сақинаның ауданы π·{p.get('R')}² − π·{p.get('r')}², бүкіл дөңгелектің ауданы "
                         f"π·{p.get('R')}²"}[k]
        return (diag,
                ["Жазықтықтағы фигураға лақтырылған нүкте үшін P = S(қолайлы аймақ) / S(бүкіл фигура)",
                 areas,
                 "Қолайлы аймақтың ауданын бүкіл фигураның ауданына бөл"
                 + (": π көбейткіші қысқарады" if round_ else "")],
                ("Дөңгелектің радиусын екі есе арттырса, оның ауданы неше есе артады? Бұл сенің шешіміңде "
                 "ескерілген бе?" if round_ else
                 "Шаршының қабырғасын екі есе арттырса, оның ауданы неше есе артады? Бұл сенің шешіміңде "
                 "ескерілген бе?"))


# -------------------------------- 8. предел отношения многочленов при неопределённости 0/0

class ZeroOverZeroLimit(DistinctTopic):
    """lim (x→a) P/Q, где P = A(x − a)(x − p) или A(x − a), Q = B(x − a)(x − q) или B(x − a)."""

    name = "предел отношения многочленов при неопределённости 0/0"
    level = UNI
    errors = ("leading_coefficients_ratio", "factor_sign_slip")

    def params(self, rng):
        return {"kind": pick(rng, "qq", "qq", "qq", "ql", "lq"), "a": nz(rng, -4, 4),
                "A": pick(rng, 1, 1, 1, 2, 3, -1), "B": pick(rng, 1, 1, 1, 2, 3, -1),
                "p": rng.randint(-5, 5), "q": rng.randint(-5, 5), "w": rng.randrange(3)}

    @staticmethod
    def num_cs(p):
        """Коэффициенты числителя (от младшей степени)."""
        A, a, r = p["A"], p["a"], p["p"]
        return [-A * a, A] if p["kind"] == "lq" else [A * a * r, -A * (a + r), A]

    @staticmethod
    def den_cs(p):
        B, a, r = p["B"], p["a"], p["q"]
        return [-B * a, B] if p["kind"] == "ql" else [B * a * r, -B * (a + r), B]

    @staticmethod
    def reduced(p, pp=None, qq=None):
        """Числитель и знаменатель после сокращения на (x − a), вычисленные при x = a."""
        a = p["a"]
        pp = p["p"] if pp is None else pp
        qq = p["q"] if qq is None else qq
        n = p["A"] if p["kind"] == "lq" else p["A"] * (a - pp)
        d = p["B"] if p["kind"] == "ql" else p["B"] * (a - qq)
        return n, d

    def answer(self, p):
        a, kind = p["a"], p["kind"]
        if kind != "lq" and p["p"] == a or kind != "ql" and p["q"] == a:
            return None  # двойной корень: после сокращения неопределённость остаётся
        if kind == "qq" and p["p"] == p["q"]:
            return None  # дробь сокращается до постоянной
        if any(abs(c) > 40 for c in self.num_cs(p) + self.den_cs(p)):
            return None
        x = Fraction(*self.reduced(p))
        if x == 0 or abs(x) > 20 or x.denominator > 12:
            return None
        return fr(x)

    def mistake(self, p, err):
        if err == "leading_coefficients_ratio":  # правило для x → ∞
            return fr(Fraction(p["A"], p["B"])) if p["kind"] == "qq" else None
        if p["kind"] != "lq":  # второй множитель числителя записан с неверным знаком
            if p["p"] == 0:
                return None
            n, d = self.reduced(p, pp=-p["p"])
        else:  # то же в знаменателе
            if p["q"] == 0:
                return None
            n, d = self.reduced(p, qq=-p["q"])
        return fr(Fraction(n, d)) if d != 0 else None

    def expr(self, p) -> str:
        return f"lim (x→{num(p['a'])}) ({pstr(self.num_cs(p))})/({pstr(self.den_cs(p))})"

    def task(self, p, lang):
        e = self.expr(p)
        P, Q, a = pstr(self.num_cs(p)), pstr(self.den_cs(p)), num(p["a"])
        if lang == "ru":
            return (f"Найдите предел: {e}. {RU_FR}",
                    f"Вычислите {e}. {RU_FR}",
                    f"Найдите предел функции f(x) = ({P})/({Q}) при x → {a}. {RU_FR}")[p["w"]]
        return (f"Шекті табыңыз: {e}. {KK_FR}",
                f"{e} шегін есептеңіз. {KK_FR}",
                f"f(x) = ({P})/({Q}) функциясының x → {a} кезіндегі шегін табыңыз. {KK_FR}")[p["w"]]

    def texts(self, p, lang, err):
        a = p["a"]
        X, xa = num(a), lin(a)
        P, Q = pstr(self.num_cs(p)), pstr(self.den_cs(p))
        in_num = p["kind"] != "lq"  # где ученик ошибся в знаке
        poly_, c, r = (P, p["A"], p["p"]) if in_num else (Q, p["B"], p["q"])
        bad = f"{lead(c)}{xa}{lin(-r)}"
        vieta = f"{par(a)}·x₂ = {num(a * r)}"
        if lang == "ru":
            which, which_acc = ("числителя", "числитель") if in_num else ("знаменателя", "знаменатель")
            if err == "":
                return (self.safe(p, lang,
                                  f"Верно: ты разложил числитель и знаменатель на множители, сократил дробь на "
                                  f"общий множитель {xa} и подставил x = {X}.",
                                  "Верно: ты разложил числитель и знаменатель на множители, сократил дробь на "
                                  "общий множитель и подставил предельное значение x."),
                        ["Если подстановка x = a даёт 0/0, то x = a — корень и числителя, и знаменателя, "
                         "поэтому оба делятся на (x − a)",
                         "Правило «отношение старших коэффициентов» относится только к пределу при x → ∞"],
                        self.safe(p, lang,
                                  f"Почему после сокращения на {xa} предел можно найти подстановкой x = {X}, а до "
                                  f"сокращения — нельзя?",
                                  "Почему после сокращения на общий множитель предел можно найти простой "
                                  "подстановкой, а до сокращения — нельзя?"))
            if err == "leading_coefficients_ratio":
                return (f"Ты взял отношение старших коэффициентов, но так находят предел при x → ∞, а здесь "
                        f"x → {X}: подстановка даёт неопределённость 0/0, и её нужно раскрыть.",
                        [f"Подставь x = {X}: числитель и знаменатель обращаются в нуль, значит, оба делятся на "
                         f"{xa}",
                         f"Разложи {P} и {Q} на множители, выделив множитель {xa}; второй корень каждого "
                         f"из них найди по теореме Виета",
                         f"Сократи дробь на {xa} и подставь x = {X} в то, что осталось"],
                        "Чему равен lim (x→1) (x² − 1)/(x² − x)? Совпадает ли он с отношением старших "
                        "коэффициентов?")
            return (f"Ты ошибся в знаке, раскладывая {which_acc} на множители: произведение {bad} не равно {poly_}.",
                    [f"x = {X} — корень {which}, поэтому {poly_} = {lead(c)}{xa}(x − x₂), где x₂ — второй корень",
                     f"Найди x₂ по теореме Виета: {vieta}",
                     f"Сократи дробь на {xa} и подставь x = {X}"],
                    f"Раскрой скобки в своём разложении {which}: получается ли {poly_}?")
        which, which_acc = ("алымның", "алымды") if in_num else ("бөлімнің", "бөлімді")
        if err == "":
            return (self.safe(p, lang,
                              f"Дұрыс: сен алым мен бөлімді көбейткіштерге жіктеп, бөлшекті ортақ {xa} "
                              f"көбейткішіне қысқарттың да, x = {X} мәнін қойдың.",
                              "Дұрыс: сен алым мен бөлімді көбейткіштерге жіктеп, бөлшекті ортақ көбейткішке "
                              "қысқарттың да, x-тің шектік мәнін қойдың."),
                    ["x = a мәнін қойғанда 0/0 шықса, x = a алымның да, бөлімнің де түбірі болады, сондықтан "
                     "екеуі де (x − a) өрнегіне бөлінеді",
                     "«Ең жоғары дәрежелердің коэффициенттерінің қатынасы» ережесі тек x → ∞ кезіндегі шекке "
                     "қолданылады"],
                    self.safe(p, lang,
                              f"Неліктен {xa} өрнегіне қысқартқаннан кейін шекті x = {X} мәнін қою арқылы табуға "
                              f"болады, ал қысқартқанға дейін болмайды?",
                              "Неліктен ортақ көбейткішке қысқартқаннан кейін шекті мәнді тікелей қою арқылы табуға "
                              "болады, ал қысқартқанға дейін болмайды?"))
        if err == "leading_coefficients_ratio":
            return (f"Сен ең жоғары дәрежелердің коэффициенттерінің қатынасын алдың, бірақ шекті бұлай x → ∞ "
                    f"кезінде табады, ал мұнда x → {X}: мәнді қойғанда 0/0 анықталмағандығы шығады, оны ашу керек.",
                    [f"x = {X} мәнін қой: алым да, бөлім де нөлге айналады, демек, екеуі де {xa} өрнегіне "
                     f"бөлінеді",
                     f"{P} және {Q} көпмүшелерін {xa} көбейткішін бөліп шығарып, көбейткіштерге жікте; "
                     f"әрқайсысының екінші түбірін Виет теоремасы бойынша тап",
                     f"Бөлшекті {xa} өрнегіне қысқартып, қалған өрнекке x = {X} мәнін қой"],
                    "lim (x→1) (x² − 1)/(x² − x) неге тең? Ол ең жоғары дәрежелердің коэффициенттерінің "
                    "қатынасымен сәйкес келе ме?")
        return (f"Сен {which_acc} көбейткіштерге жіктегенде таңбадан қателестің: {bad} көбейтіндісі {poly_} "
                f"өрнегіне тең емес.",
                [f"x = {X} — {which} түбірі, сондықтан {poly_} = {lead(c)}{xa}(x − x₂), мұндағы x₂ — екінші түбір",
                 f"x₂ түбірін Виет теоремасы бойынша тап: {vieta}",
                 f"Бөлшекті {xa} өрнегіне қысқартып, x = {X} мәнін қой"],
                f"Өз жіктеуіңдегі жақшаларды ашып көр: {poly_} шыға ма?")


# ------------------------------------------------------------------------------- сборка

TOPICS: list[Topic] = [QuotientDerivative(), SegmentExtremes(), SubstitutionIntegral(), ComplexProduct(),
                       MatrixProduct(), DotProduct(), GeometricProbability(), ZeroOverZeroLimit()]


def generate(rng: random.Random) -> list[dict]:
    return generate_topics(TOPICS, rng, SUBJECT)
