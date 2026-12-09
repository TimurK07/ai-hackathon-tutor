"""Проверка ожидания одной дискретной величины с явно заданным распределением."""

import re
import unicodedata
from fractions import Fraction
from itertools import combinations

_NUM = r"[+-]?[0-9]{1,8}(?:[.,][0-9]{1,8}|\s*/\s*[0-9]{1,8})?"
_UNKNOWN = r"(?:[pq](?:_?\d+)?|\?|(?:остальн\w*|оставш\w*)(?: вероятность)?|қалғаны?)"
_PAIR = re.compile(rf"[pр]\s*\(\s*[xх]\s*=\s*({_NUM})\s*\)\s*=\s*({_NUM}\s*%?|{_UNKNOWN})")
_SEP = re.compile(r"\s*;\s*|,\s+|\s+(?:и|или|және|немесе|пен)\s+")
_X = r"[xх]"
_SYMBOL = rf"(?:[emем]\s*\(\s*{_X}\s*\)|[emем]\s*\[\s*{_X}\s*\])"
_RU = rf"(?:математическое\s+ожидание|матожидание)(?:\s+(?:(?:случайной\s+)?величины\s+)?(?:{_X}|{_SYMBOL}))?"
_KK = rf"(?:{_SYMBOL}\s+)?(?:[xх](?:-тің)?(?: кездейсоқ шамасының)?\s+)?математикалық\s+(?:күтім\w*|күтіл\w*|күту\w*|үміт\w*)(?:\s+{_SYMBOL})?"
_ASK = re.compile(rf"(?:найди(?:те)?|вычисли(?:те)?|определи(?:те)?|чему равно)\s+(?:{_RU}|{_SYMBOL})|"
                  rf"(?:{_KK}|{_SYMBOL})(?:\s+мәнін)?\s+(?:тап|табыңыз|есепте|есептеңіз|анықта|анықтаңыз|қанша)")
_PRECISION = {"цел": 0, "десят": 1, "сот": 2, "тысяч": 3,
              "бүтінге": 0, "ондық": 1, "жүздік": 2, "мыңдық": 3}
_ROUND = re.compile(r"(?:если ответ нецелый,? )?округлите(?: (?:его|ответ|результат))? до (цел|десят|сот|тысяч)\w*|"
                    r"(?:жауабы бүтін болмаса,? |жауапты )?(бүтінге|ондық|жүздік|мыңдық)\w*"
                    r"(?: дейін)? (?:дөңгелектеңіз|дөңгелекте)")


def _number(token):
    token = token.strip().replace("−", "-")
    if not re.fullmatch(_NUM, token):
        raise ValueError
    return Fraction(re.sub(r"\s+", "", token).replace(",", "."))


def _probability(token):
    token = token.strip()
    if re.fullmatch(_UNKNOWN, token):
        return None
    return _number(token.removesuffix("%")) / (100 if token.endswith("%") else 1)


def _pairs(description):
    """Явные P(X=x) либо два сопоставленных списка. Порядок исходов сохраняется."""
    if _PAIR.search(description):
        tail = _PAIR.sub("@", description)
        if not re.fullmatch(r"(?:(?:распределение|ықтималдықтар)\s*:\s*)?@(?:\s*(?:;|,|и|және)\s*@)+", tail):
            return None
        return [(x, p) for x, p in _PAIR.findall(description)]
    # Каждая вероятность стоит непосредственно рядом со своим исходом.
    named = re.fullmatch(r"(?:случайная величина )?[xх] (?:принимает значение|равна|равен) (.+)", description)
    if named:
        pair = rf"({_NUM}) с вероятностью ({_NUM}\s*%?|{_UNKNOWN})"
        tail = re.sub(pair, "@", named[1])
        if re.fullmatch(r"@(?:\s*(?:;|,|и|или|, а|, или)\s*@)+", tail):
            return re.findall(pair, named[1])
    patterns = (
        r"(?:случайная величина |величина )?[xх] (?:может принимать|принимает) значения\s*:?\s*(.+?)"
        r"(?:\s+с вероятностями|[.;]\s*(?:их )?вероятности)\s*:?\s*(?:соответственно\s+)?(.+?)(?:\s+соответственно)?",
        r"(?:значения|значения величины) [xх]\s*:\s*(.+?)\s*[.;,]\s*(?:их )?вероятности\s*:\s*(.+)",
        r"[xх] (?:кездейсоқ )?шамасы (.+?) мәндерін\s+(?:сәйкесінше\s+)?(.+?)\s+ықтималдықтарымен қабылдайды",
        r"[xх] (?:кездейсоқ )?шамасы (.+?) мәндерін қабылдайды[.;]\s*(?:олардың )?ықтималдықтары\s*:?\s*"
        r"(?:сәйкесінше\s+)?(.+)",
        r"[xх](?:-тің)? (?:мүмкін )?мәндері\s*:\s*(.+?)\s*[.;,]\s*(?:олардың )?ықтималдықтары\s*:\s*(.+)",
    )
    for pattern in patterns:
        match = re.fullmatch(pattern, description)
        if match:
            values = _SEP.split(match[1].strip(" []{}"))
            probabilities = _SEP.split(match[2].strip(" []{}"))
            if len(values) == len(probabilities):
                return list(zip(values, probabilities))
    return None


def _rounded(value, places):
    if places is None:
        return value
    scale = 10 ** places
    rounded = (abs(value) * scale + Fraction(1, 2)) // 1
    return Fraction(rounded if value >= 0 else -rounded, scale)


def _diagnosis(values, products, weights, student, places):
    total = sum(products)
    candidates = [("mean", sum(values) / len(values)), ("sum", sum(values)),
                  ("divide", total / len(values)), ("prob", sum(weights))]
    candidates.extend(("omit", total - product) for product in products if product)
    for a, b in combinations(range(len(values)), 2):
        if weights[a] != weights[b]:
            candidates.append(("swap", total + (values[a]-values[b])*(weights[b]-weights[a])))
    matches = {label for label, result in candidates if _rounded(result, places) == student}
    return matches.pop() if len(matches) == 1 else "unknown"


_DIAG = {
    "correct": ("Верно. Результат согласуется со средним, взвешенным по вероятностям исходов.",
                "Дұрыс. Нәтиже ықтималдықтарымен салмақталған орташа мәнге сәйкес келеді."),
    "mean": ("Твоё число получается при обычном усреднении значений. Здесь у исходов разные вероятности.",
             "Сенің мәнің нәтижелердің жай арифметикалық ортасын алғанда шығады. Олардың ықтималдықтары әртүрлі."),
    "omit": ("Твоё число совпадает с неполной суммой. Проверь, включил ли ты произведение для каждого исхода.",
             "Сенің мәнің толық емес қосындыға тең. Әрбір нәтиже үшін тиісті көбейтіндіні қостың ба?"),
    "swap": ("Такое число получается при перестановке весов. Сверь пары «значение — его вероятность».",
             "Ықтималдықтардың орнын ауыстырғанда осындай мән шығады. Әр мәнге өз ықтималдығын сәйкестендір."),
    "divide": ("Такое число получается при дополнительном делении взвешенной суммы на число исходов.",
               "Салмақталған қосындыны нәтижелер санына тағы бөлгенде осындай мән шығады."),
    "sum": ("Твоё число совпадает с суммой самих значений. Вклад каждого исхода зависит от его вероятности.",
            "Сенің мәнің нәтижелердің жай қосындысына тең. Әр нәтиженің үлесі оның ықтималдығына байланысты."),
    "prob": ("Твоё число совпадает с суммой вероятностей. Для среднего нужны также значения, которым они соответствуют.",
             "Сенің мәнің ықтималдықтар қосындысына тең. Орташа мәнді табу үшін нәтижелердің өздері де қажет."),
    "unknown": ("Твоё число расходится со взвешенной суммой. Сверь знак каждого значения и вероятность именно этого исхода.",
                "Сенің мәнің салмақталған қосындыға сәйкес келмейді. Әр мәннің таңбасын және соған тиесілі ықтималдықты тексер."),
}


def feedback(row: dict) -> dict | None:
    if row.get("subject") != "math" or row.get("language") not in ("ru", "kk"):
        return None
    text = unicodedata.normalize("NFKC", row["task"]).casefold().replace("−", "-")
    if len(text) > 1600:
        return None
    variables = set(re.findall(r"(?<!\w)[xyzξζх](?!\w)", text))
    if len(variables) == 1:
        variable = variables.pop()
        text = re.sub(rf"(?<!\w){variable}(?!\w)", "x", text)
    sections = [s.strip().rstrip(".?!") for s in re.split(r"(?<=[.!?])\s+", " ".join(text.split()))]
    requests = [s for s in sections if _ASK.fullmatch(s)]
    rounding = [m for s in sections if (m := _ROUND.fullmatch(s))]
    if len(requests) != 1 or len(rounding) > 1:
        return None
    desc = ". ".join(s for s in sections if s not in requests and not _ROUND.fullmatch(s))
    pairs = _pairs(desc)
    if not pairs or not 2 <= len(pairs) <= 12:
        return None
    try:
        values = [_number(x) for x, _ in pairs]
        weights = [_probability(p) for _, p in pairs]
        gold, student = (_number(row[k]) for k in ("correct_answer", "student_answer"))
    except (ValueError, ZeroDivisionError):
        return None
    if len(set(values)) != len(values) or weights.count(None) > 1:
        return None
    missing = None in weights
    if missing:
        weights[weights.index(None)] = 1 - sum(p for p in weights if p is not None)
    if min(weights) < 0 or sum(weights) != 1:
        return None
    products = [x*p for x, p in zip(values, weights)]
    places = _PRECISION[next(group for group in rounding[0].groups() if group)] if rounding else None
    if _rounded(sum(products), places) != gold:
        return None
    label = "correct" if gold == student else _diagnosis(values, products, weights, student, places)
    kk = row["language"] == "kk"
    if kk:
        steps = ["Әр мәнге кестеде өз ықтималдығын сәйкестендір."]
        if missing:
            steps.append("Белгісіз ықтималдықты табу үшін бірден белгілі ықтималдықтардың қосындысын азайт.")
        steps.append("Әр мәнді өз ықтималдығына көбейтіп, шыққан көбейтінділерді таңбаларымен қос.")
        question = "Тапқан орташа мәнің ең кіші мәннен кем емес және ең үлкен мәннен артық емес пе?"
    else:
        steps = ["Составь пары из каждого значения и его вероятности."]
        if missing:
            steps.append("Чтобы восстановить неизвестную вероятность, вычти сумму известных вероятностей из единицы.")
        steps.append("Умножь каждое значение на его вероятность и сложи произведения с учётом знаков.")
        question = "Может ли взвешенное среднее быть меньше наименьшего исхода или больше наибольшего? Почему?"
    return {"diagnosis": _DIAG[label][kk], "hint_steps": steps, "check_question": question}
