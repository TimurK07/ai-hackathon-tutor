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
_SCALES = {**_UNITS, **_DATA}
_NUMBER = r"([0-9]{1,12}(?:[,.][0-9]{1,8})?)"
_UNIT = r"([^\W\d_]+(?:/[^\W\d_]+)?)"
_EQUALITY = re.compile(rf"{_NUMBER}\s*{_UNIT}\s*=\s*{_NUMBER}\s*{_UNIT}[.!]?")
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
    left, right = (_NAMES.get(unit.casefold(), unit) for unit in (match[2], match[4]))
    if left == right or left not in _SCALES or right not in _SCALES:
        return hint
    l_kind, l_scale = _SCALES[left]
    r_kind, r_scale = _SCALES[right]
    if l_kind != r_kind or l_scale == r_scale:
        return hint
    lhs, rhs = (Fraction(raw.replace(",", ".")) for raw in (match[1], match[3]))
    true_rhs = lhs * l_scale / r_scale
    # Допускаем округление до последнего показанного знака в результате.
    places = len(match[3].replace(",", ".").partition(".")[2])
    if abs(true_rhs - rhs) <= Fraction(1, 2 * 10 ** places):
        return hint
    guidance = _GENERAL
    if (left, right) == ("бит", "байт"):
        guidance = _BIT_TO_BYTE
    elif (left, right) == ("байт", "бит"):
        guidance = _BYTE_TO_BIT
    return guidance[language == "kk"]
