"""Проверка явно записанного численного перевода единиц в шаге-подсказке."""

import re
from fractions import Fraction

from app.leak import _UNITS

# Кбайт и Кбит без указания соглашения могут использовать десятичную
# или двоичную приставку. Такие обозначения не входят в эту проверку.
_DATA = {"бит": ("data", 1), "байт": ("data", 8),
         "Kibit": ("data", 1024), "KiB": ("data", 8192),
         "Mibit": ("data", 1024**2), "MiB": ("data", 8 * 1024**2)}
_NAMES = {form: symbol for symbol, words in {
    "бит": "бит бита битов bit bits", "байт": "байт байта байтов byte bytes",
    "м": "метр метра метров", "см": "сантиметр сантиметра сантиметров",
    "км": "километр километра километров", "г": "грамм грамма граммов",
    "кг": "килограмм килограмма килограммов", "с": "секунда секунды секунд",
    "мин": "минута минуты минут минуту", "ч": "час часа часов сағат",
}.items() for form in words.split()}
_SCALES = {**_UNITS, **_DATA, "л": ("volume", Fraction(1, 1000)),
           "мл": ("volume", Fraction(1, 1_000_000))}
for _length in ("км", "м", "дм", "см", "мм"):
    _scale = _UNITS[_length][1]
    _SCALES[_length + "²"] = ("area", _scale ** 2)
    _SCALES[_length + "³"] = ("volume", _scale ** 3)

# Разделяем мантиссу и порядок, чтобы при записи 3·10⁻⁴ точность
# округления тоже была порядка 10⁻⁴. Поддерживаем только явные степени.
_SUPER = str.maketrans("⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻−", "0123456789+--")
_MANTISSA = r"[0-9]{1,12}(?:[,.][0-9]{1,8})?"
_ORDER = r"(?:[eEеЕ][+−-]?[0-9]{1,2}|\s*[·×*]\s*10(?:\^[+−-]?[0-9]{1,2}|[⁺⁻]?[⁰¹²³⁴⁵⁶⁷⁸⁹]{1,2}))"
_NUMBER = rf"{_MANTISSA}(?:{_ORDER})?"
_VALUE = re.compile(rf"({_MANTISSA})({_ORDER})?")
_UNIT = r"[^\W\d_]+(?:[²³]|\^[23]|[23]|/[^\W\d_]+)?"
_EQUALITY = re.compile(rf"({_NUMBER})\s*({_UNIT})\s*=\s*({_NUMBER})\s*({_UNIT})[.!]?")
# Бесспорные подписи и повелительные инструкции. Категоричное равенство
# в цитате, предположении или вопросе может быть объектом обсуждения.
_WORD = r"[а-яёәіңғүұқөһ]+"
_INSTRUCTION = re.compile(
    rf"(?:(?:переведи|вырази|преобразуй|умножь|раздели|вычисли|найди)(?: {_WORD}){{0,5}}|"
    rf"(?:{_WORD} ){{0,5}}(?:айналдыр|ауыстыр|түрлендір|көбейт|бөл|есепте|тап)|"
    rf"(?:правильн(?:ый|ое)|верн(?:ый|ое)) (?:результат|число|значение|равенство)|"
    rf"(?:{_WORD} ){{0,3}}дұрыс (?:сан|мән|нәтиже|теңдік))", re.I)
_CONTEXT = re.compile(
    r"\b(?:не|нет|если|ли|разве|ты|ученик\w*|тво\w*|ошиб\w*|невер\w*|неправ\w*|"
    r"почему|чуж\w*|ответ\w*|утвержд\w*|цитат\w*|высказыван\w*|предполо\w*|допуст\w*|"
    r"округ\w*|пример\w*|прибли\w*|около|провер\w*|сравни\w*|"
    r"қате\w*|емес|егер|сен\w*|оқушы\w*|қател\w*|дөңгел\w*|жуық\w*|шама\w*|"
    r"неге|неліктен|қалай|теріс|жауап\w*|жауаб\w*|пікір\w*|тұжырым\w*|жорамал\w*|"
    r"тексер\w*|салыстыр\w*|болж\w*)\b", re.I)
_BIT_TO_BYTE = (
    "Чтобы перевести биты в байты, раздели число битов на количество битов в одном байте.",
    "Битті байтқа айналдыру үшін бит санын бір байттағы бит санына бөл.",
)
_BYTE_TO_BIT = (
    "Чтобы перевести байты в биты, умножь число байтов на количество битов в одном байте.",
    "Байтты битке айналдыру үшін байт санын бір байттағы бит санына көбейт.",
)
_GENERAL = (
    "Определи коэффициент перевода между исходной и требуемой единицами. Примени его к величине и проверь результат обратным действием.",
    "Бастапқы және қажетті өлшем бірліктерінің арасындағы қатынасты анықта. Сол қатынаспен түрлендіріп, кері амалмен тексер.",
)


def _measurement(raw: str) -> tuple[Fraction, Fraction]:
    mantissa, order = _VALUE.fullmatch(raw).groups()
    places = len(mantissa.replace(",", ".").partition(".")[2])
    exponent = 0
    if order:
        # Нормализуем только порядок: символы ²/³ в обозначениях единиц несут другой смысл.
        order = re.sub(r"\s+", "", order).translate(_SUPER)
        exponent = int(re.sub(r"^(?:[eEеЕ]|[·×*]10\^?)", "", order))
    scale = Fraction(10) ** exponent
    return Fraction(mantissa.replace(",", ".")) * scale, scale / (2 * 10 ** places)


def _unit(raw: str) -> str:
    unit = _NAMES.get(raw.casefold(), raw)
    return re.sub(r"\^?([23])$", lambda m: "²" if m[1] == "2" else "³", unit)


def checked_conversion(hint: str, language: str) -> str:
    if "=" not in hint or language not in ("ru", "kk"):
        return hint
    prefix, separator, body = hint.strip().partition(":")
    if not separator:
        body = prefix
    elif not _INSTRUCTION.fullmatch(prefix) or _CONTEXT.search(prefix):
        return hint
    match = _EQUALITY.fullmatch(body.strip())
    if not match:
        return hint
    left, right = _unit(match[2]), _unit(match[4])
    if left == right or left not in _SCALES or right not in _SCALES:
        return hint
    l_kind, l_scale = _SCALES[left]
    r_kind, r_scale = _SCALES[right]
    if l_kind != r_kind or l_scale == r_scale:
        return hint
    lhs, _ = _measurement(match[1])
    rhs, tolerance = _measurement(match[3])
    true_rhs = lhs * l_scale / r_scale
    if abs(true_rhs - rhs) <= tolerance:
        return hint
    guidance = _GENERAL
    if (left, right) == ("бит", "байт"):
        guidance = _BIT_TO_BYTE
    elif (left, right) == ("байт", "бит"):
        guidance = _BYTE_TO_BIT
    elif l_kind in ("area", "volume") and left.endswith(("²", "³")) and right.endswith(("²", "³")):
        if l_kind == "volume":
            guidance = ("Найди коэффициент перевода длин, затем возведи его в куб для перевода объёма.",
                        "Ұзындық бірліктерінің қатынасын тап. Көлемді түрлендіру үшін сол қатынасты кубта.")
        else:
            guidance = ("Найди коэффициент перевода длин, затем возведи его в квадрат для перевода площади.",
                        "Ұзындық бірліктерінің қатынасын тап. Ауданды түрлендіру үшін сол қатынасты квадратта.")
    return guidance[language == "kk"]
