"""Проверка разбавления водой для школьной модели аддитивных объёмов."""

import re
from decimal import Decimal, ROUND_HALF_UP, localcontext

_NUM = r"(?:0|[1-9][0-9]{0,7})(?:[.,][0-9]{1,8})?"
_CONC = r"(?:ммоль|моль)\s*/\s*(?:л|дм³)"
_VOL = r"(?:мл|л|миллилитр(?:а|ов)?|литр(?:а|ов)?)"
_UNIT = rf"(?:{_CONC}|{_VOL})"
_MEASURE = re.compile(rf"(?<![\w.,%+−-])({_NUM})\s*({_UNIT})(?!\w)")
_UNSUPPORTED = re.compile(
    r"%|(?<!\w)(?:м?г|кг|мкмоль)\s*/|масс\w*|тығыздық\w*|плотност\w*|отобра\w*|отли\w*|испар\w*|"
    r"осад\w*|реакци\w*|нейтрали\w*|булан\w*|буфер\w*|тұнба\w*|бейтарап\w*|почти|приблизительн\w*|шамамен|жуық|"
    r"\b(?:не|емес|қоспа\w*|сұйылтпа\w*|сколько раз|қанша есе)\b")
_WATER = re.compile(r"\b(?:вод[а-я]*|су|суды|сумен|судың)\b")
_DILUTE = re.compile(r"разбав\w*|сұйылт\w*|доба\w*|доли\w*|долей\w*|дов[её]\w*|қос\w*|жеткіз\w*")
_ROUND = (("сотых|жүздікке", 2), ("десятых|ондыққа", 1), ("тысячных|мыңдыққа", 3))
_WATER_TARGET = re.compile(r"сколько\s+(?:(?:миллилитр\w*|литр\w*|мл|л)\s+)?воды|"
                            r"объ[её]м\s+(?:добавленн\w*\s+)?воды|"
                            r"(?:неше|қанша)\s+(?:(?:миллилитр|литр|мл|л)\s+)?су\b|"
                            r"қосылған судың көлемі")
_CONC_TARGET = re.compile(r"(?:чему равна|какова|какая|какой будет|найди(?:те)?|определи(?:те)?|вычисли(?:те)?)\s+"
                           r"(?:(?:нов\w*|конечн\w*|итогов\w*|молярн\w*)\s+){0,2}концентрац|"
                           r"концентрация\w*\s+(?:(?:нешеге|неге)\s+тең|қандай|қанша|табыңыз|тап|есептеңіз|анықтаңыз)")
_TO = re.compile(r"до\s+(?:(?:общего|конечного|итогового)\s+)?(?:(?:отметки|метки|объ[её]ма)\s+)?(@[ab]@)|"
                 r"(@[ab]@)(?:-?(?:ге|ға|ке|қа))?\s+(?:дейін|жеткіз)|"
                 r"(?:соңғы|жалпы) көлем\w*\s+(@[ab]@)|(?:конечный|общий) объ[её]м (?:составил|стал) (@[ab]@)")
_ADDED = re.compile(r"(?:доба\w*|доли\w*|прили\w*)\s+(?:вод\w*\s+(?:объ[её]мом\s+)?(@[ab]@)|(@[ab]@)\s+(?:(?:чист|дистиллированн)\w*\s+)?вод\w*)|"
                    r"(@[ab]@)\s+(?:вод\w*\s+(?:доба|доли)|(?:(?:таза|тазартылған)\s+)?су\s+қос)")
_INITIAL = r"(?:{v}\s+(?:(?:исходного|бастапқы)\s+)?(?:раствор|ерітінді)|(?:раствор\w*\s+объ[её]мом|(?:исходный|начальный)\s+объ[её]м|(?:бастапқы|ерітіндінің)\s+көлемі)\s*{v})"
_FACTOR = re.compile(rf"(?:разбавили|разбавлен\w*)\s+(?:водой\s+)?в\s+({_NUM})\s+раз|"
                     rf"({_NUM})\s+есе\s+сұйылт\w*")
_ACID = re.compile(r"(?<!\w)(?:hcl|hno[3₃]|hbr|hi|солян\w* кислот\w*|азотн\w* кислот\w*|тұз қышқылы\w*|азот қышқылы\w*)(?!\w)")


def _decimal(raw):
    return Decimal(raw.replace(",", "."))


def _unit(raw):
    unit = raw.replace(" ", "")
    if "/" in unit:
        return "c", Decimal("0.001") if unit.startswith("ммоль") else Decimal(1)
    return "v", Decimal("0.001") if unit.startswith(("мл", "миллилитр")) else Decimal(1)


def _answer(raw, kind, default):
    match = re.fullmatch(rf"\s*({_NUM})(?:\s*({_UNIT}))?\s*", str(raw).lower())
    if not match:
        return None
    if match[2]:
        actual, scale = _unit(match[2])
        if actual != kind:
            return None
    else:
        scale = default
    return _decimal(match[1]) * scale


def _requested_scale(task, kind, default):
    # Единица ответа рядом с вопросом, например «сколько миллилитров воды»
    # или «в ммоль/л?». Без уточнения используем единицу исходной величины.
    if kind == "v":
        match = re.search(rf"(?:сколько|неше|қанша)\s+({_VOL})(?!\w)", task)
        if match:
            return _unit(match[1])[1]
    unit = _CONC if kind == "c" else _VOL
    match = re.search(rf"(?:\b(?:в|қанша|неше)\s+|\()({unit})(?:\)|-?мен)?\s*[?.!]", task)
    return _unit(match[1])[1] if match else default


def _select(row, task, kind, scale, expected, alternatives):
    gold = _answer(row.get("correct_answer"), kind, scale)
    student = _answer(row.get("student_answer"), kind, scale)
    if gold is None or student is None:
        return None
    places = next((n for rgx, n in _ROUND if re.search(rgx, task)), None)

    def rounded(value):
        if places is None:
            return value
        with localcontext() as ctx:
            ctx.prec = 64
            return (value / scale).quantize(Decimal(1).scaleb(-places), rounding=ROUND_HALF_UP) * scale

    if rounded(expected) != gold:
        return None
    if student == gold:
        return "right"
    matches = [key for key, value in alternatives.items() if rounded(value) == student]
    return matches[0] if len(matches) == 1 else None


def _capture(regex, text):
    matches = list(regex.finditer(text))
    if len(matches) != 1:
        return None
    return next(group for group in matches[0].groups() if group is not None)


# Диагноз численной ошибки, шаги и проверочный вопрос. Ответы не содержат
# числовых подстановок, поэтому подходят и для других исходных данных.
_MESSAGES = {
    "right": ("Верно. Твой результат согласуется с сохранением количества растворённого вещества при разбавлении водой.",
              "Дұрыс. Жауабың сұйылтқанда еріген зат мөлшерінің сақталуына сәйкес келеді."),
    "total": ("Твоё число совпадает с объёмом всего раствора после разбавления. В вопросе нужен объём добавленной воды.",
              "Сенің мәнің сұйылтқаннан кейінгі ерітіндінің толық көлеміне тең. Есепте қосылған судың көлемі сұралған."),
    "water": ("Твоё число получается при делении количества вещества на объём добавленной воды. Для молярной концентрации нужен объём всего раствора.",
              "Сенің мәнің зат мөлшерін қосылған судың көлеміне бөлгенде шығады. Молярлық концентрацияны табу үшін бүкіл ерітіндінің көлемі керек."),
    "twice": ("Твоё число получается, если прибавить к исходному объёму конечный объём. Он уже включает исходный раствор.",
              "Сенің мәнің бастапқы көлемге шартта берілген соңғы көлемді қосқанда шығады. Соңғы көлемге бастапқы ерітінді де кіреді."),
    "unchanged": ("Твоё число совпадает с исходной концентрацией. При добавлении воды количество растворённого вещества сохраняется, а объём увеличивается.",
                  "Сенің мәнің бастапқы концентрацияға тең. Су қосқанда еріген зат мөлшері сақталады, ал ерітіндінің көлемі артады."),
    "ph_initial": ("Твоё число соответствует pH до разбавления. В сильной одноосновной кислоте при разбавлении уменьшается концентрация ионов водорода.",
                   "Сенің мәнің сұйылтуға дейінгі pH мәніне сәйкес келеді. Күшті бірнегізді қышқылды сұйылтқанда сутек иондарының концентрациясы азаяды."),
    "ph_right": ("Верно. Твой pH согласуется с концентрацией ионов водорода после разбавления сильной одноосновной кислоты.",
                 "Дұрыс. Сенің pH мәнің күшті бірнегізді қышқылды сұйылтқаннан кейінгі сутек иондарының концентрациясына сәйкес келеді."),
}
_GUIDE = {
    "v": (("Вырази обе концентрации в одинаковых единицах. Приравняй произведения концентрации на объём до и после разбавления.",
           "Вырази полный конечный объём через обе концентрации и исходный объём.",
           "Вычти из полного конечного объёма первоначальный объём раствора."),
          ("Екі концентрацияны бірдей өлшем бірлігімен жаз. Сұйылтуға дейінгі және кейінгі концентрация мен көлемнің көбейтінділерін теңестір.",
           "Екі концентрация мен бастапқы көлем арқылы соңғы толық көлемді тап.",
           "Соңғы көлемнен ерітіндінің бастапқы көлемін шегер.")),
    "c": (("Вырази исходную концентрацию в молях на литр и умножь её на объём в литрах, чтобы найти количество вещества.",
           "Определи объём всего раствора после добавления воды и вырази его в литрах.",
           "Раздели сохранившееся количество вещества на полный конечный объём и приведи результат к указанным единицам."),
          ("Бастапқы концентрацияны моль/л бірлігімен жазып, литрмен алынған көлемге көбейт. Осылайша еріген зат мөлшерін табасың.",
           "Су қосылғаннан кейінгі ерітіндінің толық көлемін литрмен өрнекте.",
           "Сақталған зат мөлшерін ерітіндінің соңғы толық көлеміне бөл. Нәтижені сұралған өлшем бірлігімен жаз.")),
    "ph": (("Запиши исходную концентрацию кислоты в молях на литр и раздели её на коэффициент разбавления.",
            "При полной диссоциации этой одноосновной кислоты концентрация ионов водорода равна новой концентрации кислоты.",
            "Найди pH как отрицательный десятичный логарифм концентрации ионов водорода."),
           ("Қышқылдың бастапқы концентрациясын моль/л бірлігімен жазып, сұйылту еселігіне бөл.",
            "Бұл бірнегізді қышқыл толық диссоциацияланғанда сутек иондарының концентрациясы қышқылдың жаңа концентрациясына тең болады.",
            "Сутек иондары концентрациясының ондық логарифмін алып, оның таңбасын өзгертіп pH мәнін тап.")),
}
_QUESTION = {
    "v": ("Как по начальному и конечному объёмам раствора определить, сколько воды долили?", "Ерітіндінің бастапқы және соңғы көлемдері арқылы қанша су қосылғанын қалай табасың?"),
    "c": ("Какой объём стоит в знаменателе молярной концентрации после разбавления и что в него входит?",
          "Сұйылтқаннан кейін молярлық концентрацияны есептегенде бөлімге қандай көлемді жазасың және оған не кіреді?"),
    "ph": ("Почему при добавлении воды к этому раствору pH увеличивается?",
           "Бұл ерітіндіге су қосқанда pH неліктен артады?"),
}


def feedback(row: dict) -> dict | None:
    if row.get("subject") != "chemistry" or row.get("language") not in ("ru", "kk"):
        return None
    task = " ".join(str(row.get("task", "")).lower().split())
    if not _WATER.search(task) or not _DILUTE.search(task) or _UNSUPPORTED.search(task) or "@" in task:
        return None
    volumes, concentrations = {}, []

    def mark(match):
        kind, scale = _unit(match[2])
        value = _decimal(match[1]) * scale
        if kind == "c":
            concentrations.append((value, scale))
            return "@c@"
        tag = ("@a@", "@b@")[len(volumes)] if len(volumes) < 2 else "@extra@"
        volumes[tag] = value, scale
        return tag

    marked = _MEASURE.sub(mark, task)
    if not concentrations or any(v <= 0 for v, _ in [*volumes.values(), *concentrations]):
        return None
    initial_c, scale = concentrations[0]
    if re.search(r"\bph\b", task):
        acid = _ACID.search(marked)
        dilution = _capture(_FACTOR, marked)
        if len(concentrations) != 1 or volumes or not acid or not dilution:
            return None
        # Разрешаем только запрос конечного pH названной сильной одноосновной кислоты.
        if re.search(r"до разбавления|сұйылтуға дейінгі|изменени\w* ph|ph өзгеріс", task):
            return None
        if not re.search(r"(?:найди(?:те)?|каков|определи(?:те)?)\s+ph\b|ph мәнін (?:тап|табыңыз|анықта|есепте)", task):
            return None
        rest = _ACID.sub("", _FACTOR.sub("", marked))
        if re.search(r"\d|[a-z]|әлсіз|слаб|щелоч|сілті|смес|қоспа|кислот|қышқыл", rest.replace("ph", "").replace("@c@", "")) or len(_ACID.findall(marked)) != 1:
            return None
        factor = _decimal(dilution)
        final_c = initial_c / factor if factor > 1 else 0
        if not Decimal("0.00001") <= final_c < initial_c <= 1:
            return None
        kind = "ph"
        verdict = _select(row, task, kind, Decimal(1), -final_c.log10(), {"ph_initial": -initial_c.log10()})
        if verdict == "right":
            verdict = "ph_right"
    elif len(concentrations) == 2 and len(volumes) == 1 and _WATER_TARGET.search(task):
        if re.search(r"\d", marked) or not re.search(r"(?:получить|стала|снизить до)[^.!?]{0,45}@c@|@c@\s+ерітінді алу", marked):
            return None
        kind = "v"
        initial_v, v_scale = next(iter(volumes.values()))
        if not re.search(_INITIAL.format(v="@a@"), marked):
            return None
        target_c = concentrations[1][0]
        if target_c >= initial_c:
            return None
        final_v = initial_c * initial_v / target_c
        verdict = _select(row, task, kind, _requested_scale(task, kind, v_scale), final_v - initial_v, {"total": final_v})
    elif len(concentrations) == 1 and len(volumes) == 2 and _CONC_TARGET.search(task):
        if re.search(r"\d|концентрац\w* (?:в )?(?:исходн|начальн)\w* раствор", marked):
            return None
        kind = "c"
        to, added = _capture(_TO, marked), _capture(_ADDED, marked)
        if bool(to) == bool(added):
            return None
        end = to or added
        start = next(key for key in volumes if key != end)
        if not re.search(_INITIAL.format(v=start), marked):
            return None
        initial_v, given_v = volumes[start][0], volumes[end][0]
        final_v = given_v if to else initial_v + given_v
        if final_v <= initial_v:
            return None
        amount = initial_v * initial_c
        alternatives = {"water": amount / (final_v - initial_v), "unchanged": initial_c}
        if to:
            alternatives["twice"] = amount / (initial_v + given_v)
        verdict = _select(row, task, kind, _requested_scale(task, kind, scale), amount / final_v, alternatives)
    else:
        return None
    if not verdict:
        return None
    language = int(row["language"] == "kk")
    return {"diagnosis": _MESSAGES[verdict][language], "hint_steps": list(_GUIDE[kind][language]),
            "check_question": _QUESTION[kind][language]}
