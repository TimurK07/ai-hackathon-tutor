"""Проверка численного шага в теореме косинусов для двух сторон и угла между ними."""

from __future__ import annotations

import math
import re

_NUMBER = r"\d+(?:[.,]\d+)?"
_ANGLE = re.compile(rf"({_NUMBER})\s*(?:°|градус\w*)", re.I)
_LENGTH = re.compile(rf"\s*([+]?(?:{_NUMBER}))\s*(км|дм|см|мм|м)?\s*", re.I)
_UNIT = re.compile(r"(?<=\d)\s*(км|дм|см|мм|м)\b", re.I)
_TARGET = re.compile(r"треть(?:ю|я|ей)\s+сторон|длин\w*\s+третьей\s+стороны|"
                     r"үшінші\s+қабырға|қарсы\s+жатқан\s+қабырға", re.I)
_ROUNDING = ((r"до\s+тысячных|мыңдыққа\s+дейін", 3),
             (r"до\s+сотых|жүздікке\s+дейін", 2),
             (r"до\s+десятых|ондыққа\s+дейін", 1),
             (r"до\s+цел(?:ого|ых)|бүтінге\s+дейін", 0))
_CORRECT = (
    "Верно. Такая длина согласуется с теоремой косинусов для двух данных сторон и угла между ними.",
    "Дұрыс. Бұл ұзындық берілген екі қабырға мен олардың арасындағы бұрыш үшін косинустар теоремасына сәйкес келеді.",
)
_UNCERTAIN = (
    "Твоё число не согласуется с теоремой косинусов. Проверь знак перед косинусом и переход от квадрата длины к длине.",
    "Жауабың косинустар теоремасына сәйкес келмейді. Косинустың алдындағы таңбаны және қабырға квадратының түбірін тексер.",
)
_MISTAKES = {
    "right_angle": (
        "Твоё число получается по теореме Пифагора. Здесь угол между известными сторонами отличается от прямого.",
        "Сенің мәнің Пифагор теоремасын қолданғанда шығады. Берілген екі қабырғаның арасындағы бұрыш тік емес."),
    "sign": (
        "Твоё число получается, если прибавить произведение с косинусом. В теореме косинусов перед этим произведением стоит минус.",
        "Сенің мәнің косинусы бар көбейтіндіні қосқанда шығады. Косинустар теоремасында сол көбейтіндінің алдында минус тұрады."),
    "factor": (
        "Твоё число получается, если взять произведение сторон и косинуса только один раз. В формуле это произведение удваивается.",
        "Сенің мәнің екі қабырға мен косинустың көбейтіндісін бір рет қана алғанда шығады. Формулада бұл көбейтінді екі еселенеді."),
    "square": (
        "Твоё число совпадает с квадратом стороны. Для длины остался шаг с извлечением корня.",
        "Сенің мәнің қабырғаның квадратына тең. Ұзындықты табу үшін квадрат түбір алу керек."),
}
_HINTS = (
    ("Обозначь известные стороны через a и b, а угол между ними через γ.",
     "Запиши c² = a² + b² − 2ab·cos γ для стороны напротив этого угла.",
     "Подставь данные и возьми положительный квадратный корень. Округляй в конце."),
    ("Берілген қабырғаларды a және b, ал олардың арасындағы бұрышты γ деп белгіле.",
     "Осы бұрышқа қарсы жатқан қабырға үшін c² = a² + b² − 2ab·cos γ теңдеуін жаз.",
     "Мәндерді қойып, оң квадрат түбірді ал. Ең соңында дөңгелекте."),
)
_CHECK = (
    "Как по знаку косинуса данного угла сравнить c² и a² + b²?",
    "Берілген бұрыш косинусының таңбасы c² пен a² + b² шамаларын салыстыруға қалай көмектеседі?",
)


def _measurement(text: str, precision: int | None) -> tuple[float, float, str] | None:
    match = _LENGTH.fullmatch(text)
    if not match:
        return None
    raw = match[1].replace(",", ".")
    number = float(raw)
    places = len(raw.partition(".")[2])
    tolerance = 0.5 * 10 ** -max(places, precision or 0) if places or precision is not None else 0.0
    return number, tolerance, (match[2] or "").lower()


def _matches(expected: float, observed: tuple[float, float, str]) -> bool:
    return abs(expected - observed[0]) <= observed[1] + 4 * math.ulp(expected)


def triangle_feedback(row: dict, student_right: bool) -> dict | None:
    """Возвращает подсказку, только если прочитанные величины воспроизводят верный ответ."""
    if row.get("subject") != "math" or row.get("language") not in ("ru", "kk"):
        return None
    task = row["task"].casefold()
    if not _TARGET.search(task) or not re.search(r"треугольник|үшбұрыш", task):
        return None
    if not re.search(r"между|арасындағы", task):
        return None
    angles = list(_ANGLE.finditer(task))
    if len(angles) != 1:
        return None
    angle = angles[0]
    sides = re.findall(_NUMBER, task[:angle.start()] + " " + task[angle.end():])
    precision = next((places for pattern, places in _ROUNDING if re.search(pattern, task)), None)
    gold = _measurement(row["correct_answer"], precision)
    student = _measurement(row["student_answer"], precision)
    if len(sides) != 2 or not gold or not student:
        return None
    units = set(_UNIT.findall(task)) | {u for u in (gold[2], student[2]) if u}
    if len(units) > 1 or re.search(r"(?<!\w)[−-]\s*\d", task):
        return None
    a, b, degrees = (float(x.replace(",", ".")) for x in (*sides, angle[1]))
    if min(a, b) <= 0 or max(a, b) > 1e12 or not 0 < degrees < 180:
        return None
    radians = math.radians(degrees)
    # Эта форма устойчива и при малом угле между почти равными сторонами.
    c = math.hypot(a - b, 2 * math.sqrt(a * b) * math.sin(radians / 2))
    if not _matches(c, gold):
        return None
    lang = int(row["language"] == "kk")
    diagnosis = _CORRECT if student_right else _UNCERTAIN
    if not student_right:
        squares = a * a + b * b
        cross = a * b * math.cos(radians)
        alternatives = {"right_angle": math.hypot(a, b),
                        "sign": math.sqrt(max(0.0, squares + 2 * cross)),
                        "factor": math.sqrt(max(0.0, squares - cross)),
                        "square": c * c}
        matches = [name for name, value in alternatives.items() if _matches(value, student)]
        if len(matches) == 1:
            diagnosis = _MISTAKES[matches[0]]
    return {"diagnosis": diagnosis[lang], "hint_steps": list(_HINTS[lang]),
            "check_question": _CHECK[lang]}
