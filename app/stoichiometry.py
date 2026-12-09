"""Исправляет вопрос, в котором названный лимитирующий реагент объявлен избыточным."""

import re

_SUBSCRIPTS = str.maketrans("₀₁₂₃₄₅₆₇₈₉", "0123456789")
# Нейтральные формулы без скобок и зарядов. Регистр важен: Co и CO — разные вещества.
_FORMULA = r"(?:[A-Z][a-z]?[0-9]*)+"
_TERM = rf"(?:[1-9][0-9]*\s*)?{_FORMULA}"
_EQUATION = re.compile(rf"(?<![\w+)])({_TERM}(?:\s*\+\s*{_TERM})+)\s*(?:→|->|⟶)\s*{_TERM}(?![\w(])")
_F = rf"(?-i:({_FORMULA}))"

# Полные высказывания: условие, отрицание, цитата или упоминание второго
# вещества не являются утверждением об избытке именно этого реагента.
_LIMITING = {
    "ru": re.compile(
        rf"(?:(?:верно|правильно)[.!:]\s*)?(?:{_F}\s+(?:в недостатке|лимитирует реакцию|"
        rf"[—–-]\s*лимитирующий реагент)|лимитирующий реагент\s*[—–:-]\s*{_F})"
        r"(?:,\s*расч[её]т вед[её]тся по нему)?[.!]?", re.I),
    "kk": re.compile(
        rf"(?:дұрыс[.!:]\s*)?(?:{_F}\s+(?:жетіспейді|[—–-]\s*шектеуші реагент)|"
        rf"шектеуші реагент\s*[—–:-]\s*{_F})(?:,\s*есеп сол бойынша жүргізіледі)?[.!]?", re.I),
}
_EXCESS = {
    "ru": re.compile(
        rf"(?:сколько\s+(?:(?:граммов|молей|г|моль)\s+)?{_F}\s+останется в избытке|"
        rf"какая масса\s+{_F}\s+останется в избытке|сколько граммов избыточного\s+{_F}\s+останется)\?", re.I),
    "kk": re.compile(
        rf"(?:{_F}\s+қанша (?:грамы|молі) артық қалады|қанша (?:грамм|моль)\s+{_F}\s+артық қалады)\?", re.I),
}

_QUESTION = {
    "ru": "Как по отношению количества вещества каждого реагента к его коэффициенту проверить, останется ли какой-либо реагент после реакции?",
    "kk": "Әр реагенттің зат мөлшерін оның коэффициентіне бөліп, реакция соңында артық зат қалатынын не қалмайтынын қалай тексересің?",
}


def _named_reagent(pattern, text):
    match = pattern.fullmatch(" ".join(text.translate(_SUBSCRIPTS).split()))
    return next((part for part in match.groups() if part is not None), None) if match else None


def correct_excess_question(row, answer) -> None:
    """Меняет только вопрос. На вердикт и числовой ответ не опирается."""
    lang = row.get("language")
    if answer is None or row.get("subject") != "chemistry" or lang not in _QUESTION:
        return
    reagent = _named_reagent(_EXCESS[lang], answer.check_question)
    if not reagent or reagent != _named_reagent(_LIMITING[lang], answer.diagnosis):
        return
    task = row["task"].translate(_SUBSCRIPTS)
    if len(task) > 2000 or len(re.findall(r"→|->|⟶|⇌|⇄|↔|=>", task)) != 1:
        return
    equation = _EQUATION.search(task)
    if not equation or task[:equation.start()].rstrip().endswith("+"):
        return
    if reagent in re.findall(_FORMULA, equation[1]):
        answer.check_question = _QUESTION[lang]
