"""Численная проверка общей скорости двух тел после полностью неупругого удара."""

from __future__ import annotations

import math
import re
from decimal import Decimal, ROUND_HALF_UP

from app.leak import reveals_result

_DEC = r"[0-9]{1,7}(?:[.,][0-9]{1,6})?"
_MASS = re.compile(rf"(?<![\w.,+/-])({_DEC})\s*кг\b")
_SPEED = re.compile(rf"(?<![\w.,+/-])([+-]?{_DEC})\s*м\s*/\s*с\b")
_ANSWER = re.compile(rf"([+-]?{_DEC})(?:\s*/\s*([1-9][0-9]{{0,6}}))?\s*(?:м\s*/\s*с)?")
_BODY = re.compile(r"\b(?:тележк|вагон|платформ|шар|брус|тело|тел[ау]|арб[аә]|дене|шарик|кесек|перв|втор|бірінш|екінш)\w*")
_REST = re.compile(r"неподвижн|поко(?:я|и)|покоится|покое|стои[тм] на месте|тыныштықта|тыныштық күйде|тыныш тұр|қозғалыссыз|қозғалмай")
_STICK = re.compile(r"сцеп(?:л|и|я)|слип|слива|застря|дви(?:га|жу)\w*\s+(?:дальше\s+)?вместе|"
                    r"(?:абсолютно|полностью|совершенно) неупруг|жабыс|ілініс|тіркес|бірге қозғ|"
                    r"(?:толық|абсолют(?:ті)?|мүлдем) серпімсіз")
_TARGET = re.compile(r"(?:най(?:ди|ти)|определи|вычисли|каков[аы]|какую|какая|чему равна|с какой)\w*\s+"
                     r"(?:(?:их|будет|общ\w*|конечн\w*|совместн\w*|модуль|проекци[юя]|"
                     r"скорост[ьи]\s+и\s+направление)\s+){0,3}скорост|"
                     r"(?:қандай\s+жылдамдық|жылдамды[қғ]\w*\s+(?:[а-яәіңғүұқөһ/\-]+\s+){0,4}"
                     r"(?:тап|табы|анықта|есепте|қандай|неге тең|неше))")
_EXCLUDED = re.compile(r"\b(?:не|угол\w*|под углом|перпендикуляр\w*|относительно|отск\w*|"
                       r"упруг\w*|пружин\w*|взрыв\w*|треть\w*|ускорен\w*|импульс силы|внешн\w* сил\w*|"
                       r"км\s*/|грамм\w*|серпімді\w*|серіппе\w*|бұрыш\w*|салыстыр\w*|"
                       r"үшінші\w*|үдеу\w*|сыртқы күш\w*|соқтықпай\w*|бөлін\w*|емес|ажыра\w*|"
                       r"ілініспе\w*|жабыспа\w*|тіркеспе\w*|қозғалмады)\b")
# A split is accepted only when each side independently describes one body with its mass
# and a speed (or rest). Equivalent splits are fine; conflicting assignments are not.
_SPLIT = re.compile(r"(?:[;,.!?](?!\d)|\s[—–]\s|\b(?:а|ал|и|және|с|со|в)\s+|"
                    r"(?=\b(?:массасы|бірінш\w*|екінш\w*|втор\w*)\b))")
_AXIS = ((r"вправо|оңға|оң бағытта", 1), (r"влево|солға|теріс бағытта", -1))
_OPPOSITE = re.compile(r"навстречу|противоположн\w* направлен|в обратную сторону|қарама[- ]қарсы|бір-біріне қарсы|қарсы бағыт|қарсы келе")
_SAME = re.compile(r"вдогонку|догоня|одном направлении|том же направлении|бір бағытта|бағыттас|қуып жет")
_ROUND = ((r"до сотых|жүздікке дейін", 2), (r"до десятых|ондыққа дейін", 1),
          (r"до тысячных|мыңдыққа дейін", 3), (r"до цел(?:ых|ого)|бүтінге дейін", 0))


def _number(text: str) -> float:
    return float(text.replace(",", "."))


def _observation(raw: str) -> float | None:
    m = _ANSWER.fullmatch(str(raw).strip().lower().replace("−", "-"))
    return _number(m[1]) / int(m[2] or "1") if m else None


def _signed_direction(raw: str) -> int | None:
    if raw.startswith("-"):
        return -1
    return 1 if raw.startswith("+") else None


def _body(text: str):
    masses, speeds = _MASS.findall(text), _SPEED.findall(text)
    rest = bool(_REST.search(text))
    if len(masses) != 1 or len(speeds) + rest != 1 or not _BODY.search(text):
        return None
    directions = {value for words, value in _AXIS if re.search(words, text)}
    if len(directions) > 1:
        return None
    raw = speeds[0] if speeds else "0"
    value = _number(raw)
    direction = next(iter(directions), None)
    given_sign = _signed_direction(raw)
    if given_sign is not None:
        if direction and direction != given_sign:
            return None
        direction = given_sign
    mass = _number(masses[0])
    return (mass, abs(value), direction) if mass > 0 else None


def _ordered_bodies(task: str):
    """Two explicit parallel lists e.g. masses and speeds «соответственно»."""
    if not re.search(r"соответственно|тиісінше|сәйкесінше", task) or not _BODY.search(task):
        return None
    masses, speeds = list(_MASS.finditer(task)), list(_SPEED.finditer(task))
    if len(masses) != 2 or len(speeds) != 2 or masses[1].end() >= speeds[0].start():
        return None
    conjunction = r"\s*(?:и|және|мен|пен|бен|,)\s*"
    for first, second in (masses, speeds):
        if not re.fullmatch(conjunction, task[first.end():second.start()]):
            return None
    if any(re.search(words, task) for words, _ in _AXIS):
        return None
    bodies = [(_number(mass[1]), abs(_number(speed[1])), _signed_direction(speed[1]))
              for mass, speed in zip(masses, speeds)]
    return bodies if all(mass > 0 for mass, _, _ in bodies) else None


def _collision(task: str):
    if len(_MASS.findall(task)) != 2 or not 1 <= len(_SPEED.findall(task)) <= 2:
        return None
    # Avoid borrowing an axis, speed, or mass from a further observation or a subproblem.
    unparsed = _MASS.sub(" ", _SPEED.sub(" ", task))
    if re.search(r"\d", unparsed) or re.search(r"после удара.*?\d|соқтығысудан кейін.*?\d", task):
        return None
    opposite, same = bool(_OPPOSITE.search(task)), bool(_SAME.search(task))
    if opposite and same:
        return None
    descriptions = []
    ordered = _ordered_bodies(task)
    if ordered:
        descriptions.append(ordered)
    for cut in _SPLIT.finditer(task):
        first, second = _body(task[:cut.start()]), _body(task[cut.end():])
        if first and second:
            descriptions.append((first, second))
    pairs = set()
    for first, second in descriptions:
        m, u, a = first
        n, v, b = second
        relative = -1 if opposite else 1 if same else None
        if u and v:
            if relative is None and (a is None or b is None):
                continue
            if relative:
                if a and b and a * b != relative:
                    continue
                a = a or (b * relative if b else 1)
                b = b or a * relative
        pairs.add((m, u * (a or 1), n, v * (b or 1)))
    return pairs.pop() if len(pairs) == 1 else None


_DIAGNOSIS = {
    "correct": ("Верно. При сцеплении тела движутся с общей скоростью, а их суммарный импульс сохраняется.",
                "Дұрыс. Соқтығысудан кейін денелер бірге қозғалады, ал олардың толық импульсі сақталады."),
    "energy": ("Твоё число получается при сохранении кинетической энергии. При сцеплении часть этой энергии переходит во внутреннюю энергию.",
               "Сенің нәтижең кинетикалық энергия сақталады деп есептегенде шығады. Денелер соқтығысып, бірге қозғалғанда кинетикалық энергияның бір бөлігі ішкі энергияға айналады."),
    "average": ("Твоё число совпадает с простым средним начальных скоростей. Здесь вклад каждой скорости зависит от массы тела.",
                "Сенің нәтижең бастапқы жылдамдықтардың арифметикалық ортасына тең. Мұнда әр жылдамдықты тиісті дененің массасымен бірге ескеру керек."),
    "sign": ("Твоё число получается, если изменить знак одного из начальных импульсов. Знаки задаёт направление движения относительно одной оси.",
             "Сенің нәтижең бастапқы импульстердің бірінің таңбасын ауыстырғанда шығады. Импульс проекциясының таңбасы қозғалыс бағытына және осьтің оң бағытына тәуелді."),
    "rest_mass": ("Твоё число получается при делении импульса на массу лишь того тела, которое до удара покоилось. После сцепления этот импульс несут оба тела.",
                  "Сенің нәтижең импульсті бастапқыда тыныш тұрған дененің массасына ғана бөлгенде шығады. Соқтығысудан кейін екі дене де бірге қозғалады."),
    "mass": ("Твоё число получается при делении общего импульса на массу лишь одного тела. После сцепления движутся оба тела.",
             "Сенің нәтижең толық импульсті тек бір дененің массасына бөлгенде шығады. Соқтығысудан кейін екі дене де бірге қозғалады."),
}

_HINTS = (
    ("Выбери ось вдоль движения. Для каждого тела умножь массу на проекцию его начальной скорости.",
     "Сложи проекции начальных импульсов на выбранную ось с учётом знаков. При сцеплении полный импульс сохраняется.",
     "Раздели сумму проекций импульсов на общую массу, чтобы найти проекцию скорости после сцепления."),
    ("Қозғалыс бойымен ось таңда. Әр дененің массасын оның бастапқы жылдамдығының осы осьтегі проекциясына көбейт.",
     "Бастапқы импульстерді таңбаларын ескеріп қос. Денелер бірге қозғалғанда толық импульс сақталады.",
     "Ортақ жылдамдықтың проекциясын табу үшін толық импульстің осы осьтегі проекциясын екі дененің массаларының қосындысына бөл."),
)
_CHECK = ("Как по найденной скорости и массам восстановить суммарный импульс и сверить его с начальным?",
          "Тапқан жылдамдығың мен екі дененің массалары арқылы соңғы импульсті қалай есептеп, бастапқы импульспен қалай салыстырасың?")


def _matches(value: float, answer: float, precision: int | None) -> bool:
    if math.isclose(value, answer, rel_tol=2e-15, abs_tol=1e-12):
        return True
    if precision is None:
        return False
    step = Decimal(1).scaleb(-precision)
    rounded = Decimal(str(value)).quantize(step, rounding=ROUND_HALF_UP)
    return rounded == Decimal(str(answer))


def feedback(row: dict) -> dict | None:
    """Return guided feedback only for a validated collision and a supported pupil answer."""
    if row.get("subject") != "physics" or row.get("language") not in ("ru", "kk"):
        return None
    task = " ".join(str(row.get("task", "")).lower().replace("−", "-").split())
    if len(task) > 2000:
        return None
    target = _TARGET.search(task)
    if not target or not _STICK.search(task) or _EXCLUDED.search(task):
        return None
    request = task[target.start():].split("?")[0]
    if re.search(r"до (?:удара|столкновен|сцеплен)|соқтығысқанға дейін|бастапқы жылдамды|"
                 r"кинетическ|энерги|силу|импульсті|жылу", request):
        return None
    # Signed projections require an explicit coordinate convention.
    signed = bool(re.search(r"проекци|проекция", task))
    if signed and not all(speed[0] in "+-" for speed in _SPEED.findall(task)):
        return None
    bodies = _collision(task)
    gold = _observation(row.get("correct_answer", ""))
    student = _observation(row.get("student_answer", ""))
    if bodies is None or gold is None or student is None:
        return None
    m, u, n, v = bodies
    total = m + n
    momentum = m * u + n * v

    def requested(value: float) -> float:
        return value if signed else abs(value)

    precision = next((digits for pattern, digits in _ROUND if re.search(pattern, task)), None)

    expected = requested(momentum / total)
    if not _matches(expected, gold, precision):
        return None
    reason = "correct"
    if student != gold:
        if _matches(expected, student, precision) or any(_matches(requested(speed), student, precision) for speed in (u, v)):
            return None
        candidates = {
            "mass": (requested(momentum / m), requested(momentum / n)),
            "average": (requested((u + v) / 2),),
            "sign": (requested((m * u - n * v) / total), requested((-m * u + n * v) / total)),
            "energy": (math.sqrt((m * u**2 + n * v**2) / total),),
        }
        found = [key for key, values in candidates.items() if any(_matches(value, student, precision) for value in values)]
        if len(found) != 1:
            return None
        reason = found[0]
        if reason == "mass" and (u == 0 or v == 0):
            reason = "rest_mass"
    lang = int(row["language"] == "kk")
    hints = list(_HINTS[lang])
    if not signed and (u < 0 or v < 0):
        hints[-1] += (" Для модуля скорости возьми абсолютную величину проекции.",
                      " Жылдамдықтың модулі үшін проекцияның абсолют мәнін ал.")[lang]
    answer = {"diagnosis": _DIAGNOSIS[reason][lang], "hint_steps": hints, "check_question": _CHECK[lang]}
    text = " ".join([answer["diagnosis"], *hints, answer["check_question"]])
    return None if reveals_result(text, str(row["correct_answer"]), task) else answer
