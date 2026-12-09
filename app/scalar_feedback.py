"""Validate explicit scalar answers and check individual claims in generated feedback."""

from __future__ import annotations

import re
from fractions import Fraction

from app.conversions import _NAMES, _NUMBER, _measurement
from app.conversions import _SCALES as _CONVERSION_SCALES
from app.leak import reveals_result

# Mass is in grams, as in app.conversions. Ratios use these same base units.
_SCALES = {**_CONVERSION_SCALES, "моль": ("amount", 1), "ммоль": ("amount", Fraction(1, 1000)),
           "г/моль": ("molar_mass", 1), "кг/моль": ("molar_mass", 1000),
           "Вт": ("power", 1), "кВт": ("power", 1000), "Дж": ("energy", 1),
           "кДж": ("energy", 1000), "Гц": ("frequency", 1), "кГц": ("frequency", 1000),
           "км/сағ": ("speed", Fraction(5, 18)), "%": ("fraction", Fraction(1, 100))}
_FORMS = {**_NAMES, **{unit: unit for unit in _SCALES}}
for _unit, _forms in {
    "мг": "миллиграмм миллиграмма миллиграммов", "м": "метре метрах метрмен метрге",
    "см": "сантиметрах сантиметрмен", "мм": "миллиметр миллиметра миллиметров миллиметрмен",
    "г": "граммах граммен", "кг": "килограммах килограммен",
    "моль": "моля молей молях мольмен", "ммоль": "миллимоль миллимоля миллимолей миллимольмен",
    "мин": "минут минутта минутпен", "с": "секундта секундпен секундтарда", "ч": "часов сағ сағат сағатпен",
    "Дж": "джоуль джоуля джоулей джоулях джоульмен", "кДж": "килоджоуль килоджоуля килоджоулей килоджоулях килоджоульмен",
    "Вт": "ватт ватта ваттов ваттпен", "кВт": "киловатт киловатта киловаттов",
    "Гц": "герц герца герцпен", "кГц": "килогерц килогерца",
    "%": "процент процента процентов процентах пайыз пайызы пайызбен",
}.items():
    for _form in _forms.split():
        _FORMS[_form] = _unit
for _unit in list(_SCALES):
    if _unit.endswith(("²", "³")):
        _FORMS[_unit[:-1] + ("^2" if _unit[-1] == "²" else "^3")] = _unit
# Kept out of the spelling table. A bare fraction can be paired with an
# explicit percentage when the question asks for a probability as a decimal.
_SCALES["unit_fraction"] = ("fraction", 1)
_UNITS_RE = "|".join(re.escape(key) for key in sorted(_FORMS, key=len, reverse=True))
_FRACTION = r"[0-9]{1,12}\s*/\s*[0-9]{1,12}"
_NUMERIC = rf"(?P<sign>[+−-]?)(?P<number>{_FRACTION}|{_NUMBER})"
_SINGLE = re.compile(rf"{_NUMERIC}\s*(?P<unit>{_UNITS_RE})?")
_QUANTITY = re.compile(rf"(?<![\w.,⁻]){_NUMERIC}\s*(?P<unit>{_UNITS_RE})(?![\w/²³])")
_TARGET = re.compile(rf"(?<!\w)(?:(?i:в|сколько|неше|қанша)\s+(?P<after>{_UNITS_RE})(?!\w)|"
                     rf"(?P<before>[а-яёәіңғүұқөһ]+(?:мен|пен|бен))\b)")
_DECIMALS = {"цел": 0, "десят": 1, "сот": 2, "тысяч": 3, "бүтін": 0, "ондық": 1, "жүздік": 2, "мыңдық": 3}
_ROUND = re.compile(r"(?:округли\w*\s+до|с точностью до)\s+(цел|десят|сот|тысяч)\w*|"
                    r"(бүтін|ондық|жүздік|мыңдық)(?:қа|ке|ға|ге)?(?: үлеске)? дейін\s+дөңгелек\w*")
_ASK = re.compile(r"\b(?:найд\w*|определ\w*|вычисл\w*|сколько|каков\w*|какую|какая|какой|неше|қанша|табыңыз|тап|есепте\w*|анықта\w*)\b")
_ABSTAIN = re.compile(r"\b(?:кпд|эхо\w*|отраж\w*|туда|обратно|возвращ\w*|перемен\w*|изменя\w*|"
                      r"шағыл\w*|қайтып|кері|өзгермелі|пәк|жоғалт\w*|потер\w*|смес\w*|қоспа\w*)\b")
_REFS = {
    # context, input dimensions, operation and result unit, symbolic identity, teaching phrase
    "energy": (r"энерги|работ[уыа]|энергия|жұмыс", "power", "time", "*", "energy",
               "E = P·t", "Переведи время в секунды и умножь его на мощность в ваттах.",
               "Уақытты секундпен өрнектеп, оны ваттпен берілген қуатқа көбейт."),
    "wave": (r"длин\w* волн|толқын\w* ұзынды", "speed", "frequency", "/", "length",
             "λ = v/f", "Раздели скорость распространения волны на её частоту.",
             "Толқынның таралу жылдамдығын оның жиілігіне бөл."),
    "amount": (r"количеств\w* веществ|зат мөлшер", "mass", "molar_mass", "/", "amount",
               "n = m/M", "Вырази массу в единице из числителя молярной массы и только потом выполни деление.",
               "Үлгінің массасын молярлық массаның алымындағы өлшем бірлігіне келтіріп, содан кейін ғана бөл."),
}


def _number(match):
    token = match["number"]
    if "/" in token:
        n, d = token.split("/")
        value = Fraction(int(n), int(d))
    else:
        value, _ = _measurement(token)
    return -value if match["sign"] in ("−", "-") else value


def _parse(text):
    match = _SINGLE.fullmatch(str(text).strip().replace("\u00a0", " ").replace("−", "-"))
    if not match:
        return None
    try:
        return _number(match), _FORMS.get(match["unit"])
    except ZeroDivisionError:
        return None


def _target(text):
    # A bare reference and a pupil-supplied unit can only be compared in a
    # stated output unit. Input quantities and unrelated earlier questions do
    # not establish that unit.
    sentences = re.split(r"(?<=[.?!])\s+", text)
    units = set()
    for sentence in sentences:
        if _ASK.search(sentence.casefold()) or re.search(r"ответ\s+(?:дать\s+)?в\b", sentence.casefold()):
            for match in _TARGET.finditer(sentence):
                unit = _FORMS.get(match["after"] or match["before"])
                if unit:
                    units.add(unit)
    if not units and re.search(r"вероятност|ықтималды", text, re.I) and re.search(
        r"десятичн\w* дроб|ондық бөлшек", text, re.I
    ) and not re.search(r"процент|пайыз|%", text.split("?")[-1], re.I):
        return "unit_fraction"
    return units.pop() if len(units) == 1 else None


def _precision(task):
    results = {next(_DECIMALS[item] for item in match.groups() if item) for match in _ROUND.finditer(task.casefold())}
    return results.pop() if len(results) == 1 else None


def _rounded(value, places):
    if places is None:
        return value
    scale = 10 ** places
    positive = abs(value) * scale + Fraction(1, 2)
    return Fraction((1 if value >= 0 else -1) * int(positive), scale)


def _matches(known, submitted, places):
    return submitted == known or (places is not None and submitted == _rounded(known, places))


_TOLERANCE = re.compile(
    rf"(?:допустимая абсолютная погрешность ответа (?:не более |не превышает )?{_NUMBER}|"
    rf"жауаптың (?:рұқсат етілген )?абсолют(?:тік)? (?:қателігі|қатесі) {_NUMBER}(?:-?(?:ден|дан|тен|тан) аспауы керек)?)"
)


def _within_tolerance(task, value, pupil):
    # A standalone tolerance for the final answer is in the requested units.
    # An uncertainty attached to one of the input measurements is unrelated.
    clauses = [s.strip(" .!?") for s in re.split(r"(?<=[.!?])\s+", task.casefold())]
    explicit = [s for s in clauses if _TOLERANCE.fullmatch(s)]
    if len(explicit) != 1:
        return False
    token = re.search(_NUMBER, explicit[0]).group()
    epsilon, _ = _measurement(token)
    return abs(value - pupil) <= epsilon


def compare_answers(row: dict) -> bool | None:
    """Compare checked numeric representations in the requested unit, if known."""
    gold = _parse(row.get("correct_answer", ""))
    pupil = _parse(row.get("student_answer", ""))
    if gold is None or pupil is None:
        return None
    a, u = gold
    b, v = pupil
    task = row.get("task", "")
    places = _precision(task)
    if u is None and v is None:
        return _matches(a, b, places) or _within_tolerance(task, a, b)
    target = _target(task)
    if (u is None or v is None) and target is None:
        return None
    u, v = u or target, v or target
    dim_a, scale_a = _SCALES[u]
    dim_b, scale_b = _SCALES[v]
    if dim_a != dim_b:
        return False
    if target and _SCALES[target][0] != dim_a:
        return None
    scale_out = _SCALES[target][1] if target else scale_a
    a, b = Fraction(a * scale_a, scale_out), Fraction(b * scale_b, scale_out)
    return _matches(a, b, places) or (bool(target) and _within_tolerance(task, a, b))


def _certainty(row):
    task = row.get("task", "")
    if len(task) > 1200 or _ABSTAIN.search(task.lower()) or not _ASK.search(task.lower()):
        return None
    target = _target(task)
    if target is None:
        return None
    kind = _SCALES[target][0]
    refs = [ref for ref in _REFS.values() if ref[4] == kind and re.search(ref[0], task.lower())]
    if len(refs) != 1:
        return None
    ref = refs[0]
    matches = list(_QUANTITY.finditer(task))
    if len(matches) != 2 or re.search(r"[0-9]", _QUANTITY.sub("", task)):
        return None
    inputs = {}
    try:
        for match in matches:
            dimension, scale = _SCALES[_FORMS[match["unit"]]]
            value = _number(match)
            if value <= 0:
                return None
            inputs[dimension] = (value, scale)
    except ZeroDivisionError:
        return None
    if set(inputs) != {ref[1], ref[2]}:
        return None
    left, right = inputs[ref[1]], inputs[ref[2]]
    a, b = left[0] * left[1], right[0] * right[1]
    result = a * b if ref[3] == "*" else a / b
    scale = _SCALES[target][1]

    def stated(key):
        parsed = _parse(row[key])
        if parsed is None:
            return None
        value, unit = parsed
        dim, factor = _SCALES[unit or target]
        return value * factor / scale if dim == kind else None

    gold, pupil = stated("correct_answer"), stated("student_answer")
    places = _precision(task)
    if gold is None or pupil is None or not _matches(result / scale, gold, places):
        return None
    candidates = {}
    if ref[3] == "/":
        candidates["inverse"] = b / a / scale
    # A pupil dividing the displayed mantissas without matching g and kg
    # gets this result. If both masses use the same prefix there is no error.
    if ref[4] == "amount" and left[1] != right[1]:
        candidates["mass_units"] = left[0] / right[0] / scale
    causes = [label for label, value in candidates.items() if _matches(value, pupil, places)]
    alternatives = (a + b, a * b, left[0] + right[0], left[0] * right[0])
    if causes == ["inverse"] and any(_matches(value / scale, pupil, places) for value in alternatives):
        causes = []
    return ref, _matches(result / scale, pupil, places), causes[0] if len(causes) == 1 else None


def _wrong_formula(text, identity):
    """Compare complete monomials with the verified three-quantity relation."""
    if re.search(r"\?|[«»“”]|\b(?:не|ли|если|ты|сен|емес|егер|ошиб\w*|қате\w*|"
                 r"проверь|сравни|предполож\w*|утверждени\w*|оқушы\w*|тексер\w*|пікір\w*|болж\w*)\b", text, re.I):
        return False
    result, left, op, right = re.fullmatch(r"(.) = (.)([·/])(.)", identity).groups()
    # The two inputs are independent indeterminates. A scalar equality
    # must have identical exponents of both after substitution.
    powers = {left: (1, 0), right: (0, 1), result: (1, 1 if op == "·" else -1)}
    symbols = "".join(map(re.escape, powers))
    equation = re.compile(rf"(?<![\w/])([{symbols}])\s*=\s*"
                          rf"([{symbols}](?:\s*[·*×/]?\s*[{symbols}]){{0,6}})\s*(?=[,;.!]|$)")
    for match in equation.finditer(text):
        u = v = 0
        for operator, name in re.findall(rf"([·*×/]?)\s*([{symbols}])", match[2]):
            sign = -1 if operator == "/" else 1
            x, y = powers[name]
            u, v = u + sign * x, v + sign * y
        if (u, v) != powers[match[1]]:
            return True
    return False


_UNIT_CLAIM = re.compile(r"(?:Бір\s+)?([А-Яа-яЁёӘәҒғҚқҢңӨөҰұҮүІіҺһ]+)\s+([а-яёәғқңөұүіһ]+?)(?:ге|ға|ке|қа)\s+сәйкес[.!]?", re.I)


def _wrong_units(text):
    match = _UNIT_CLAIM.fullmatch(text.strip())
    if not match:
        return False
    units = [_FORMS.get(word.casefold()) for word in match.groups()]
    return all(units) and _SCALES[units[0]][0] != _SCALES[units[1]][0]


def _invalid_sum(text, identity):
    # Adding reciprocal frequency and reciprocal speed attempts to add time
    # to time per length. Only rewrite a direct instruction, never a quotation.
    if identity != "λ = v/f":
        return False
    text = text.strip().rstrip(".!").casefold()
    pairs = (("f", "v"), ("v", "f"), ("ν", "v"), ("v", "ν"))
    return any(re.fullmatch(rf"(?:сложи\s+1\s*/\s*{a}\s+и\s+1\s*/\s*{b}|"
                            rf"1\s*/\s*{a}\s+(?:және|мен|пен)\s+1\s*/\s*{b}(?:-?н[ыі])?\s+"
                            rf"(?:қос|қосып,?\s+(?:оны\s+)?есепте))", text) for a, b in pairs)


def correct_scalar_feedback(row: dict, answer) -> None:
    """Repair individual contradictory statements of an existing model answer."""
    if answer is None or row.get("language") not in ("ru", "kk") or row.get("subject") not in ("physics", "chemistry"):
        return
    certainty = _certainty(row)
    if certainty is None:
        return
    ref, right, cause = certainty
    kk = row["language"] == "kk"
    method = ref[6 + kk]
    text = answer.diagnosis
    bad_formula = _wrong_formula(text, ref[5])
    if right and bad_formula:
        diagnosis = ("Верно. " if not kk else "Дұрыс. ") + ref[5] + "."
    elif not right and cause == "inverse" and not re.search(r"кері|обратн|орнын|орындар", text, re.I) and re.search(r"\b(?:сложил\w*|прибавил\w*|умножил\w*|қостың|көбейттің)\b", text, re.I):
        diagnosis = ("Твоё число получается при делении в обратном порядке. Сверь единицы числителя и знаменателя." if not kk else
                     "Шамаларды кері ретпен бөлгенде сенің мәнің шығады. Алым мен бөлімнің өлшем бірліктерін тексер.")
    elif not right and cause == "mass_units" and re.search(
        r"\b(?:масс\w*|масса\w*)\b.*\b(?:раздел\w*|дели\w*|бөл\w*)\b|разделил\w*\s+масс", text, re.I
    ) and not re.search(r"бірлік|перев[ео]|единиц|грам|милли|кило", text, re.I):
        diagnosis = ("Твоё число получается, если выполнить деление без перевода единиц массы. " if not kk else
                     "Массаның өлшем бірліктерін сәйкестендірмей бөлгенде сенің мәнің шығады. ") + method
    else:
        diagnosis = text
    if not reveals_result(diagnosis, row["correct_answer"], row["task"]):
        answer.diagnosis = diagnosis
    if not reveals_result(method, row["correct_answer"], row["task"]):
        answer.hint_steps = [method if _wrong_formula(step, ref[5]) or _wrong_units(step) or _invalid_sum(step, ref[5]) else step
                             for step in answer.hint_steps]
