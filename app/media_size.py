"""Проверяемые подсказки о несжатых записях и единицах объёма информации."""

from __future__ import annotations

from fractions import Fraction
import re


# Не считаем Кбайт автоматически двоичным или десятичным.
_NUMBER = r"(?<![\w.,+−/-])(?:\d{1,3}(?:[ \u202f]\d{3})+|\d{1,12})(?:[.,]\d{1,9})?"
_NUMBERS = re.compile(_NUMBER)
_UNIT = (r"(?:киб|миб|кибайт|мибайт|кбайт|мбайт|килобайт|мегабайт|кб|мб|байт|бит)"
         r"(?:тар(?:ға|да|мен)?|тер(?:ге|де|мен)?|тың|тің|пенен|пен|қа|ке|та|те|ті|ты|тен|тан|а|ов|ах|ы)?")
_DEFINITION = re.compile(rf"(?<![\w.,])1\s+({_UNIT})\s*=\s*({_NUMBER})\s*({_UNIT})\b")
_ALIASES = {"кб": "кбайт", "мб": "мбайт", "кибайт": "киб", "мибайт": "миб", "килобайт": "кбайт", "мегабайт": "мбайт"}
_ROOT = re.compile(r"кибайт|мибайт|килобайт|мегабайт|кбайт|мбайт|киб|миб|кб|мб|байт|бит")
_TARGET = re.compile(rf"(?:\b(?:в|сколько|неше|қанша)\s+({_UNIT})\b|"
                     rf"\b({_UNIT})(?:-?(?:пен|мен|қа|ке|ға|ге|та|те|да|де))\b)")
_RAW = re.compile(r"\bl?pcm\b|без\s+сжатия|несжат|сжатие\s+(?:данных\s+)?не\s+"
                  r"(?:применяется|производится|используется)|без\s+компрессии|"
                  r"сығылмаған|сығылмайды|сығусыз|сығымдалмаған|қысылмаған")
_EXCLUDE = re.compile(r"сжа[тм]|сжима|компресс|сығ|сығым|қысыл|битрейт|бит/с|бит\s+в\s+сек|"
                      r"заголов|тақырыптам|тақырыпат|турала|выравнива|дополнени|толтырғыш|"
                      r"на все каналы|на оба канала|барлық арнаға|екі арнаға бірге|bmp\b|jpeg|png\b|mp3|wav\b|округли|дөңгелек|дөңгелет|файл(?:ов|а)\s+помест|"
                      r"сколько\s+(?:запис|файлов|минут|секунд|каналов|пиксел)|неше\s+(?:жазба|файл|минут|секунд|арна|пиксел)|"
                      r"(?<!\w)[−-]\s*\d|"
                      rf"(?:,|\bили|\bи|\bнемесе|\bжәне)\s*{_UNIT}\b")
_REQUEST = re.compile(r"объ[её]м|размер|көлем|мөлшер|сколько\s+(?:бит|байт)|(?:неше|қанша)\s+(?:бит|байт)")
_QUANTITY = rf"{_NUMBER}\s*{_UNIT}"
_CONVERSION = re.compile(
    rf"(?:перевед(?:и|ите)|выраз(?:и|ите))\s+{_QUANTITY}\s+в\s+{_UNIT}|"
    rf"сколько\s+{_UNIT}\s+(?:содержится\s+)?в\s+{_QUANTITY}|"
    rf"{_QUANTITY}\s*[—–-]?\s*(?:неше|қанша)\s+{_UNIT}|"
    rf"{_QUANTITY}\s+{_UNIT}\s+(?:айналдыр\w*|түрлендір\w*)")
_AUDIO = re.compile(r"звук|аудио|дыбыс|\bl?pcm\b")
_RASTER = re.compile(r"растр|пиксел|кескін")
_FIXED = {"бит": 1, "байт": 8, "киб": 8 * 1024, "миб": 8 * 1024**2}
_POWER = {"кбайт": 1, "мбайт": 2}


def _normalize(text):
    # Сохраняем различие b (bit) и B (byte) в латинских обозначениях.
    text = re.sub(r"(?<![a-zA-Z])(KiB|MiB|kB|KB|MB)(?![a-zA-Z])",
                  lambda m: {"KiB": "КиБ", "MiB": "МиБ", "kB": "КБ", "KB": "КБ", "MB": "МБ"}[m[1]], text)
    return text.casefold().replace("\u00a0", " ")


def _number(text):
    return Fraction(text.replace(",", ".").replace(" ", "").replace("\u202f", ""))


def _unit(text):
    root = _ROOT.match(text)[0]
    return _ALIASES.get(root, root)


def _units(task):
    scales = dict(_FIXED)
    definitions = list(_DEFINITION.finditer(task))
    # В определении старшей приставки может встречаться младшая.
    for m in sorted(definitions, key=lambda m: _POWER.get(_unit(m[1]), 0)):
        left, right = _unit(m[1]), _unit(m[3])
        if right not in scales:
            return None
        new = _number(m[2]) * scales[right]
        if left in scales and scales[left] != new:
            return None
        if left in _POWER and new not in (8 * 1000 ** _POWER[left], 8 * 1024 ** _POWER[left]):
            return None
        scales[left] = new
    clean = _DEFINITION.sub(" ", task)
    if "=" in clean:  # Не разобрали одно из указанных соглашений.
        return None
    return clean, scales


def _measurement(answer, target):
    m = re.fullmatch(rf"\s*({_NUMBER})\s*({_UNIT})?\s*", _normalize(str(answer)))
    if m and (m[2] is None or _unit(m[2]) == target):
        return _number(m[1])
    return None


def _single(pattern, text):
    matches = list(re.finditer(pattern, text))
    return matches[0] if len(matches) == 1 else None


def _only_parsed_numbers(task, matches):
    spans = [(match.start(), match.end()) for match in matches]
    return all(any(start <= number.start() and number.end() <= end for start, end in spans)
               for number in _NUMBERS.finditer(task))


def _audio(task):
    rate = _single(rf"({_NUMBER})\s*(к?гц|k?hz)\b", task)
    duration = _single(rf"({_NUMBER})\s*(секунд\w*|сек|с|минут\w*|мин)\b", task)
    depth = _single(rf"({_NUMBER})\s*[-–]?\s*бит(?:а|ов|тік|тік\w*|н\w*)?\b", task)
    channel_matches = list(re.finditer(r"(?<![\d.,])([1-9]\d?)\s*[- ]?(?:канал|арна)\w*\b", task))
    counts = [int(m[1]) for m in channel_matches]
    for label, count in ((r"моно|одноканал|бір\s*арна", 1), (r"стерео|двухканал|екі\s*арна", 2)):
        if re.search(label, task):
            counts.append(count)
    if not rate or not duration or not depth or len(set(counts)) != 1:
        return None
    if not _only_parsed_numbers(task, [rate, duration, depth, *channel_matches]):
        return None
    khz = rate[2].startswith(("к", "k"))
    minutes = duration[2].startswith("мин")
    bits_per_sample = _number(depth[1])
    samples = _number(rate[1]) * (1000 if khz else 1) * _number(duration[1]) * (60 if minutes else 1)
    if bits_per_sample <= 0 or bits_per_sample > 128 or bits_per_sample % 8 or samples <= 0 or samples.denominator != 1:
        return None
    bits = samples * bits_per_sample * counts[0]
    errors = {"channels": bits / counts[0], "rate": bits / 1000 if khz else bits,
              "duration": bits / 60 if minutes else bits}
    return bits, errors


def _raster(task):
    dimensions = _single(r"(?<![\w.,])(\d{1,7})\s*[×хx]\s*(\d{1,7})\s*(?:пиксел|пиксель|px)", task)
    depth = _single(rf"({_NUMBER})\s*бит(?:а|ов)?\s*(?:/\s*|на\s+|бір\s+)(?:пиксел|пиксель)", task)
    if not depth:
        depth = _single(rf"(?:глубин\w*\s+цвета|түс\w*\s+тереңдігі)\s*[:=]?\s*({_NUMBER})\s*бит\w*\b", task)
    palette = _single(r"(?<![\d.,])(\d{1,8})\s*(?:цвет(?:а|ов)|түстен|түс(?:ті)?)\b", task)
    if not dimensions or re.search(r"канал|арна|dpi|масштаб", task):
        return None
    width, height = map(int, dimensions.groups())
    if depth and not palette:
        bpp = _number(depth[1])
        field = depth
    elif palette and not depth and re.search(r"минимальн\w*\s+(?:числ|количеств)\w*\s+бит|"
                                               r"ең\s+аз\s+бит", task):
        if int(palette[1]) < 2 or not re.search(r"для (?:каждого|одного) пикселя|на (?:один )?пиксель|"
                                                 r"каждый пиксель|(?:әр|бір) пиксел", task):
            return None
        bpp = Fraction((int(palette[1]) - 1).bit_length())
        field = palette
    else:
        return None
    if not _only_parsed_numbers(task, [dimensions, field]):
        return None
    if not width or not height or bpp <= 0 or bpp.denominator != 1 or width * bpp % 8:
        return None
    bits = width * height * bpp
    errors = {"depth": Fraction(width * height)}
    if palette:
        errors["palette"] = width * height * Fraction(palette[1])
    return bits, errors


# Порядок пар — русский и казахский.
_DIAGNOSES = {
    "correct": ("Верно. Твоё число согласуется с данными задачи и единицей ответа.",
                "Дұрыс. Жауабың есептің деректеріне және сұралған өлшем бірлігіне сәйкес келеді."),
    "generic": ("Твоё число расходится с расчётом. Подпиши единицы у промежуточных величин и проверь последний перевод.",
                "Жауабың есептелген мәнге сәйкес келмейді. Аралық шамалардың өлшем бірліктерін жазып, соңғы түрлендіруді тексер."),
    "channels": ("Твоё число получается для одного канала. В записи каждый канал хранит свои отсчёты.",
                 "Сенің мәнің бір арна үшін шығады. Жазбадағы әр арнаның өз санақтары сақталады."),
    "rate": ("Твоё число получается, если принять килогерцы за герцы. Частоту нужно выразить в отсчётах в секунду.",
             "Сенің мәнің килогерцті герц деп алғанда шығады. Жиілікті секундына алынатын санақ санымен өрнекте."),
    "duration": ("Твоё число получается, если принять минуты за секунды. Согласуй длительность с единицей частоты.",
                 "Сенің мәнің минутты секунд деп алғанда шығады. Жазба ұзақтығын жиілікке сәйкес бірлікке келтір."),
    "palette": ("Твоё число получается, если взять число цветов за число битов в пикселе.",
                "Сенің мәнің түстер санын бір пиксельдегі бит саны деп алғанда шығады."),
    "depth": ("Твоё число получается, если отвести на пиксель один бит. Используй указанную глубину цвета.",
              "Сенің мәнің әр пиксельге бір бит бөлгенде шығады. Берілген түс тереңдігін қолдан."),
    "to_bytes": ("Твоё число получается, если при переводе битов в байты умножать. Подумай, сколько групп битов образуют байты.",
                 "Сенің мәнің битті байтқа түрлендіргенде көбейтуден шығады. Биттерді бір байттан топтастыр."),
    "to_bits": ("Твоё число получается, если делить при переводе байтов в биты. Каждый байт содержит несколько битов.",
                "Сенің мәнің байтты битке түрлендіргенде бөлуден шығады. Бір байтта бірнеше бит бар."),
    "bit_byte": ("Твоё число получается, если пропустить перевод между битами и байтами.",
                 "Сенің мәнің бит пен байт арасындағы түрлендіруді өткізіп жібергенде шығады."),
    "base": ("Твоё число получается при другом значении приставки. Проверь, сколько байтов в указанной единице.",
             "Сенің мәнің префикстің басқа мәнін қолданғанда шығады. Көрсетілген бірлікте неше байт барын тексер."),
}
_HINTS = {
    "audio": (("Вырази частоту в герцах, а длительность в секундах. Их произведение даст число отсчётов в одном канале.",
               "Умножь число отсчётов на разрядность отсчёта и на число каналов."),
              ("Жиілікті герцпен, ал ұзақтықты секундпен жаз. Олардың көбейтіндісі бір арнадағы санақ санын береді.",
               "Санақ санын бір санақтағы бит санына және арна санына көбейт.")),
    "raster": (("Умножь ширину на высоту, чтобы найти число пикселей.",
                "Умножь число пикселей на количество битов, отведённых на цвет одного пикселя."),
               ("Пиксель санын табу үшін кескіннің енін биіктігіне көбейт.",
                "Пиксель санын бір пиксельдің түсіне бөлінген бит санына көбейт.")),
    "palette": (("Найди число пикселей по ширине и высоте.",
                 "Найди наименьшую длину двоичного кода, которой хватит для всех цветов. Умножь её на число пикселей."),
                ("Ені мен биіктігі бойынша пиксель санын тап.",
                 "Әр түсті ұзындығы бірдей екілік кодпен белгілеу үшін бір пиксельге кемінде неше бит қажет екенін тап. Сол бит санын пиксель санына көбейт.")),
}
_SOURCE_HINT = {
    "бит": ("Запиши данное число битов вместе с единицей измерения.", "Берілген бит санын өлшем бірлігімен бірге жаз."),
    "байт": ("Запиши данное число байтов вместе с единицей измерения.", "Берілген байт санын өлшем бірлігімен бірге жаз."),
    "prefix": ("Умножь исходное число на количество байтов в одной исходной единице.",
               "Бастапқы санды сол бірліктегі байт санына көбейт."),
}
_FROM_BYTES = {
    "бит": ("Умножь число байтов на количество битов в байте.", "Байт санын бір байттағы бит санына көбейт."),
    "байт": ("После раскрытия приставки объём уже выражен в байтах.", "Префиксті ашқаннан кейін көлем байтпен өрнектеледі."),
    "prefix": ("Раздели число байтов на количество байтов в одной требуемой единице.",
               "Байт санын сұралған бірліктегі байт санына бөл."),
}
_INVERSE = ("Проверь перевод обратным действием.", "Түрлендіруді кері амалмен тексер.")
_QUESTIONS = {
    "audio": ("Как изменится размер записи, если удвоить длительность при остальных прежних параметрах?",
              "Өзге параметрлер өзгермей, жазба ұзақтығы екі есе артса, оның көлемі қалай өзгереді?"),
    "raster": ("Как изменится объём, если удвоить ширину, сохранив высоту и глубину цвета?",
               "Биіктік пен түс тереңдігі сақталып, кескіннің ені екі есе артса, оның көлемі қалай өзгереді?"),
    "conversion": ("Как проверить перевод, выразив результат в исходных единицах?",
                   "Нәтижені бастапқы бірлікке қайта түрлендіріп, жауабыңды қалай тексересің?"),
}
_LAST = {
    "бит": ("Проверь, что полученный объём выражен в битах.", "Табылған көлемнің битпен берілгенін тексер."),
    "байт": ("Раздели общий объём в битах на число битов в байте.", "Жалпы бит санын бір байттағы бит санына бөл."),
    "prefix": ("Переведи биты в байты, затем раздели на число байтов в требуемой единице.",
               "Битті байтқа түрлендіріп, шыққан санды сұралған бірліктегі байт санына бөл."),
}


def feedback(row: dict) -> dict | None:
    if row.get("subject") != "informatics" or row.get("language") not in ("ru", "kk"):
        return None
    units = _units(_normalize(row.get("task") or ""))
    if not units:
        return None
    task, scales = units
    targets = {_unit(m[1] or m[2]) for m in _TARGET.finditer(task)}
    if (len(targets) != 1 or _EXCLUDE.search(_RAW.sub(" ", task))
            or re.search(r"\bне\s+(?:без\s+сжатия|l?pcm|стерео|моно)", task)):
        return None
    target = targets.pop()
    if target not in scales:
        return None
    source = None
    if _AUDIO.search(task) or _RASTER.search(task):
        if not _RAW.search(task) or not _REQUEST.search(task) or (_AUDIO.search(task) and _RASTER.search(task)):
            return None
        kind = "audio" if _AUDIO.search(task) else "raster"
        parsed = _audio(task) if kind == "audio" else _raster(task)
        if not parsed:
            return None
        bits, errors = parsed
        if "palette" in errors:
            kind = "palette"
        errors["bit_byte"] = bits / 8 if target == "бит" else bits * 8
    else:
        # Для простого перевода требуем одну исходную величину и явную инструкцию.
        if not _CONVERSION.fullmatch(task.strip(" .?!;()")):
            return None
        m = _single(rf"({_NUMBER})\s*({_UNIT})\b", task)
        if not m or len(re.findall(_NUMBER, task)) != 1:
            return None
        source = _unit(m[2])
        if source == target or source not in scales:
            return None
        kind = "conversion"
        bits = _number(m[1]) * scales[source]
        errors = {}
        if (source == "бит") != (target == "бит"):
            errors["bit_byte"] = bits * 8 if source == "бит" else bits / 8
            direction = "to_bytes" if source == "бит" else "to_bits"
            errors[direction] = bits * 64 if source == "бит" else bits / 64
    expected = bits / scales[target]
    if expected <= 0 or _measurement(row.get("correct_answer"), target) != expected:
        return None
    student = _measurement(row.get("student_answer"), target)
    if student is None:
        return None
    powers = {**_POWER, "киб": 1, "миб": 2}
    prefixes = [unit for unit in (source, target) if unit in powers]
    prefix = prefixes[0] if len(prefixes) == 1 else None
    if prefix:
        power = powers[prefix]
        alternative = 1000 if scales[prefix] == 8 * 1024**power else 1024
        ratio = Fraction(scales[prefix], 8 * alternative**power)
        errors["base"] = bits * ratio if prefix == target else bits / ratio
    matches = [key for key, value in errors.items() if value != bits and value / scales[target] == student]
    code = "correct" if student == expected else "generic"
    if len(matches) == 1:
        code = matches[0]
    lang = int(row["language"] == "kk")
    unit_kind = target if target in ("бит", "байт") else "prefix"
    last = _LAST[unit_kind][lang]
    if kind == "conversion":
        first = _SOURCE_HINT[source if source in ("бит", "байт") else "prefix"][lang]
        operation = last if source == "бит" else _FROM_BYTES[unit_kind][lang]
        hints = [first, operation, _INVERSE[lang]]
    else:
        hints = [*_HINTS[kind][lang], last]
    return {"diagnosis": _DIAGNOSES[code][lang], "hint_steps": hints,
            "check_question": _QUESTIONS["raster" if kind == "palette" else kind][lang]}
