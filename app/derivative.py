"""Точечная проверка производной степени линейной функции в численной точке."""

import re
from fractions import Fraction

_NUM = r"[0-9]{1,7}(?:[.,][0-9]{1,6})?"
_EXP = r"(?:\^\s*([0-9]{1,2})|([⁰¹²³⁴⁵⁶⁷⁸⁹]{1,2}))"
_SUPERSCRIPTS = str.maketrans("⁰¹²³⁴⁵⁶⁷⁸⁹", "0123456789")
_DEFINITION = re.compile(
    rf"(?<!\w)([A-Za-z])\s*\(\s*([A-Za-z])\s*\)\s*=\s*\(\s*"
    rf"([+-]?{_NUM})\s*[·*]?\s*\2\s*([+-])\s*({_NUM})\s*\)\s*{_EXP}")
_RU_VERB = r"(?:найди(?:те)?|вычисли(?:те)?|определи(?:те)?)"
_KK_VERB = r"(?:тап|табыңыз|есепте|есептеңіз|анықта|анықтаңыз)"
# Вся задача должна описывать одну функцию и просить первую производную.
# F — полное определение, D — запись производной в точке, P — присваивание аргументу.
_WORD = r"[а-яёәіңғүұқөһ]+"
_REQUEST = re.compile(
    rf"(?:{_RU_VERB} D,? (?:если (?:функция )?|для функции )?F|"
    rf"для функции F[,]? {_RU_VERB} D|"
    rf"егер F болса,? D (?:мәнін )?{_KK_VERB}|"
    rf"F функциясының P нүктесіндегі туындысын {_KK_VERB}|"
    rf"(?:{_WORD} ){{0,8}}F[.;,] "
    rf"(?:{_RU_VERB} (?:D|(?:производную|мгновенную скорость изменения(?: {_WORD}){{0,2}}) "
    rf"в (?:момент(?: времени)?|точке) P)|D (?:мәнін )?{_KK_VERB}|"
    rf"P (?:нүктесіндегі туындыны|мезетіндегі лездік өзгеру жылдамдығын) {_KK_VERB}))[.!?]?", re.I)
_NEGATIVE = re.compile(r"\b(?:не|ошиб\w*|неверн\w*|ученик\w*|емес|қате\w*|оқушы\w*|гипотез\w*|болжам\w*)\b", re.I)
_TRIG = r"(?<![A-Za-z])(?:sin|cos|tan|tg)\s*[(α-ωa-z0-9]"
_TRIG_FORMULA = re.compile(rf"(?<!\w)(?:v|[a-z][′'](?:\([^()]+\))?|скорость|туынды)\s*=\s*[^?;]*?{_TRIG}", re.I)
_FACTOR = re.compile(
    rf"(?:пропустил|потерял|забыл)\s+(?:множитель|коэффициент|умножить\s+на)\s+([+-]?{_NUM})(?!\w|[.,]\d|[·*/^])|"
    rf"(?<!\w)([+-]?{_NUM})\s+(?:көбейткішін|коэффициентін)\s+(?:ұмытып|ұмыт|ескерме)", re.I)
_EXAMPLE = re.compile(r"[?]|\b(?:если|например|сравни|пример\w*|не|нельзя|неприменим\w*|емес|егер|қолданба\w*|жарамай\w*|мысал\w*|салыстыр\w*)\b", re.I)


def _fraction(raw: str) -> Fraction:
    num, _, den = raw.replace(",", ".").partition("/")
    return Fraction(num) / int(den or "1")


def _values(row: dict) -> tuple[Fraction, Fraction, int] | None:
    task = " ".join(row["task"].replace("−", "-").split())
    definitions = list(_DEFINITION.finditer(task))
    if len(definitions) != 1:
        return None
    match = definitions[0]
    name, var, coeff, sign, const, exponent, superscript = match.groups()
    if name == var or _NEGATIVE.search(task):
        return None
    # Условие целиком проверяется по грамматике после замены распознанных выражений.
    task = task[:match.start()] + "F" + task[match.end():]
    point = re.search(rf"(?<!\w)(?:{name}\s*[′']\s*\(\s*([+-]?{_NUM})\s*\)|{var}\s*=\s*([+-]?{_NUM}))(?!\w)", task)
    if not point:
        return None
    normalized = task[:point.start()] + ("D" if point[1] else "P") + task[point.end():]
    if not _REQUEST.fullmatch(normalized):
        return None
    n = int(exponent or superscript.translate(_SUPERSCRIPTS))
    if not 2 <= n <= 16:
        return None
    a = _fraction(coeff)
    u = a * _fraction(point[1] or point[2]) + _fraction(sign + const)
    return a, u, n


_WORDING = (
    ("Твоё число получается, если взять только производную внешней степени. Осталось умножить её на производную выражения в скобках.",
     "Верно. Твоё значение согласуется с правилом дифференцирования сложной функции.",
     ("Запиши производную внешней степени, сохранив выражение в скобках.",
      "Найди производную линейного выражения в скобках и умножь на неё.",
      "Подставь заданное значение аргумента в полученную производную."),
     "Как изменится производная, если у аргумента внутри скобок поменяется коэффициент?"),
    ("Сенің мәнің сыртқы дәреженің туындысын ғана алғанда шығады. Оны жақша ішіндегі өрнектің туындысына көбейту керек.",
     "Дұрыс. Сенің мәнің күрделі функцияны дифференциалдау ережесіне сәйкес келеді.",
     ("Жақшадағы өрнекті сақтап, сыртқы дәреженің туындысын жаз.",
      "Жақшадағы сызықтық өрнектің туындысын тауып, оған көбейт.",
      "Алынған туындыға аргументтің берілген мәнін қой."),
     "Жақшадағы аргументтің коэффициенті өзгерсе, туынды қалай өзгереді?"),
)


def correct_derivative(row: dict, answer) -> None:
    """Меняет только явно несовместимый совет о тригонометрии или пропущенном множителе."""
    if answer is None or row.get("subject") != "math" or row.get("language") not in ("ru", "kk"):
        return
    wrong_steps = any(_TRIG_FORMULA.search(h) and not _EXAMPLE.search(h) for h in answer.hint_steps)
    diag = answer.diagnosis.replace("−", "-")
    factor = None if _EXAMPLE.search(diag) else _FACTOR.search(diag)
    if not wrong_steps and not factor:
        return
    values = _values(row)
    if not values:
        return
    a, u, n = values
    numbers = [str(row[key]).strip().replace("−", "-") for key in ("correct_answer", "student_answer")]
    if not all(re.fullmatch(rf"[+-]?{_NUM}(?:/[1-9][0-9]{{0,5}})?", raw) for raw in numbers):
        return
    gold, student = map(_fraction, numbers)
    outer = n * u ** (n - 1)
    if a == 0 or gold != a * outer:
        return
    right = student == gold
    if not right and (student != outer or student in (u ** n, a * u ** (n - 1), n * a * u ** n, u ** (n - 1))):
        return
    wrong_factor = factor and (right or _fraction(factor[1] or factor[2]) != a)
    if not wrong_steps and not wrong_factor:
        return
    missed, success, hints, check = _WORDING[row["language"] == "kk"]
    if wrong_factor:
        answer.diagnosis = success if right else missed
    if wrong_steps:
        answer.hint_steps = list(hints)
        if re.search(_TRIG, answer.check_question, re.I):
            answer.check_question = check
