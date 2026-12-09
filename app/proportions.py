"""Доли и проценты: проверяем основание доли, единицу и численный ход ученика."""

from fractions import Fraction
import re

from app.scalar_feedback import compare_answers

N = r"(?:\d{1,3}(?:[ \u202f]\d{3})+|\d{1,10})(?:[.,]\d{1,6})?"
VALUE = rf"{N}(?:\s*/\s*[1-9]\d{{0,6}})?"
UNIT = (
    r"килограмм\w*|грамм\w*|километр\w*|сантиметр\w*|метр\w*|литр\w*|тенге|теңге\w*|"
    r"рубл\w*|киб|миб|кг|мг|км|см|г|м|л|штук\w*|дана|блок\w*|қорап\w*|короб\w*|детал\w*|"
    r"бөлшек\w*|страниц\w*|бет\w*|билет\w*|оқушы\w*|ученик\w*"
)
MEASURE = re.compile(
    rf"(?<![\w.,−+/-])({N})\s*(?:(?:одинаков\w*|бірдей)\s+)?({UNIT})(?=\b|[-–])"
)
RATE = re.compile(
    rf"(?<![\w.,−+/-])({N})\s*(?:%|процент\w*|пайыз\w*)|"
    rf"(?<![\w.,−+/-])(\d{{1,5}}\s*/\s*[1-9]\d{{0,5}})(?=\s+(?:от|част|пут|маршрут|сумм|запас|жол|бөлі|қор))"
)
EXCLUDE = re.compile(
    r"приблизительн|шамамен|почти|частичн|пролит|потерян|вылили|төгілді|процентн\w* пункт|пайыздық тармақ|налог|алым-салық|"
    r"кредит|сложн\w* процент|годовых|жылдық|испар|булан|осад|тұнба|потер\w* при|"
    r"\bне\b|\bемес\b|(?<!\w)[−-]\s*\d|сколько раз|қанша есе|\bили\b|немесе"
)
UP = r"повыс|повыш|вырос|подня|увелич|подорож|нацен|артты|өсті|көтер|қымбат"
DOWN = r"снизи|сниж|упала|уменьш|скидк|дешев|жеңілдік|төменде|арзанда|азайды"
SPENT = (
    r"аванс|вн[её]с|опла|уплач|заня|испыт|провер|прочита|прое[хд]|оқыды|тексер|сынақтан|"
    r"израсход|потра|использова|прош[её]л|өтті|төле|жұмса|алынды|орындал|иелен"
)
LEFT = r"остало|остал|остав|остат|свобод|неопла|қал[ағды]|бос\b"
WHOLE = r"первоначальн|исходн|до скидки|до повыш|всей|всего|целого|толық|бастапқы|барлығы|жалпы"
SHARE = (
    r"сколько|како[йвя]|какую|қандай|найди|найти|определи|вычисли|чему рав|қанша|неше|"
    r"табы|тап\b|анықта|есепте"
)
WATER = r"вод[аыеу]\b|растворител|су(?:дың|ға|ды|мен|да)?\b|еріткіш"
SOLUTION = r"раствор(?:а|е|у|ом)?\b|ерітінді\w*"
PERCENT_OUT = r"процент|пайыз|%"
PRECISION = [
    (r"сотых|жүздік", 2),
    (r"десятых|ондық", 1),
    (r"тысячных|мыңдық", 3),
    (r"целых|бүтінге", 0),
]


def number(text):
    numerator, _, denominator = re.sub(r"[ \u202f]", "", text).replace(",", ".").partition("/")
    return Fraction(numerator) / int(denominator or "1")


def unit(word):
    for pattern, key, scale in [
        (r"кг|килограмм", "mass", 1000),
        (r"мг", "mass", Fraction(1, 1000)),
        (r"г", "mass", 1),
        (r"км|километр", "length", 1000),
        (r"см|сантиметр", "length", Fraction(1, 100)),
        (r"м$|метр", "length", 1),
        (r"тенге|теңге", "tenge", 1),
        (r"рубл", "ruble", 1),
        (r"киб", "binary", 1),
        (r"миб", "binary", 1024),
        (r"л$|литр", "litre", 1),
    ]:
        if re.match(pattern, word):
            return key, scale
    return "count:" + word[:4], 1


def split_question(text):
    sentences = re.split(r"[.!?;](?!\d)", text)
    for i in range(len(sentences) - 1, -1, -1):
        if re.search(SHARE, sentences[i]) and not re.match(
            r"\s*(?:ответ|жауап|если нужно|округли)", sentences[i]
        ):
            return ". ".join(sentences[:i]), ". ".join(sentences[i:])
    return "", ""


def observe(text, expected_unit):
    match = re.fullmatch(rf"\s*({VALUE})\s*(%|{UNIT})?\s*", str(text).casefold())
    if not match:
        return None
    if not match[2]:
        return number(match[1])
    seen = ("percent", 1) if match[2] == "%" else unit(match[2])
    if seen[0] == expected_unit[0]:
        return number(match[1]) * seen[1] / expected_unit[1]
    return None


def role(text, m, pat):
    # Число перед названием компонента или после прямо указанной массы компонента.
    return bool(
        re.match(rf"\s+(?:{pat})", text[m.end() :])
        or re.search(rf"(?:{pat})\s+(?:массой|массасы)\s*[-—:]?\s*$", text[: m.start()])
    )


def mixture(text, query, ms):
    if (
        len(ms) != 2
        or not re.search(r"массов\w* дол|массалық үлес", query)
        or re.search(WATER, query)
    ):
        return None
    if not re.search(PERCENT_OUT, query + " " + text) or not all(
        unit(m[2])[0] == "mass" for m in ms
    ):
        return None
    roles = [
        ("water" if role(text, m, WATER) else "solution" if role(text, m, SOLUTION) else "")
        for m in ms
    ]
    if roles.count("") != 1 or not re.search(
        r"растворил|растворен|содерж|доба|ерітіл|еріті|еріткен|ерітті|қос|бар\b", text
    ):
        return None
    solute = ms[roles.index("")]
    words = re.findall(r"[^\W\d_]{3,}", text[solute.end() :].lstrip(" -—").split(".")[0])[:3]
    if not re.search(r"растворенн\w* вещества|еріген зат", query) and not any(
        w[:3] in query for w in words if w not in ("растворили", "было", "және", "ерітілді")
    ):
        return None
    amounts = [number(m[1]) * unit(m[2])[1] for m in ms]
    component = amounts[roles.index("")]
    other = amounts[1 - roles.index("")]
    if min(other, component) <= 0:
        return None
    total = other + component if "water" in roles else other
    if component >= total:
        return None
    return (
        "mixture",
        100 * component / total,
        {"solvent": 100 * component / (total - component), "ratio": component / total},
        ("percent", 1),
    )


def ratio(text, query, ms):
    if len(ms) != 2 or not re.search(r"процент|пайыз|какую долю|қандай бөліг", query):
        return None
    if unit(ms[0][2])[0] != unit(ms[1][2])[0] or not re.search(SPENT, text):
        return None
    whole = [
        bool(re.search(r"(?:\bиз|всего|барлығы|жалпы)\s*[:—-]?\s*$", text[: m.start()]))
        for m in ms
    ]
    if sum(whole) != 1 or not (re.search(SPENT, query) or re.search(LEFT, query)):
        return None
    a, b = [number(m[1]) * unit(m[2])[1] for m in ms]
    total, part = (a, b) if whole[0] else (b, a)
    if not 0 < part < total:
        return None
    if re.search(LEFT, query):
        part = total - part
    scale = 100 if re.search(PERCENT_OUT, query) else 1
    return (
        "ratio",
        scale * part / total,
        {"reverse": scale * total / part, "other_share": scale * (total - part) / total},
        ("percent" if scale == 100 else "fraction", 1),
    )


def proportion(text, query, ms, rates):
    if (
        len(rates) not in (1, 2)
        or not ms
        or re.search(r"процент|пайыз|%|какую долю|минут|секунд|сағат|часов", query)
    ):
        return None
    if len(ms) == 2:
        # Количество одинаковых упаковок × количество единиц в каждой.
        first, last = ms
        if (
            not unit(first[2])[0].startswith("count:")
            or not re.search(r"одинаков|әрқайсы|бірдей", text)
            or not re.search(r"\bпо\s*$|әрқайсы\w*\s*$", text[: last.start()])
        ):
            return None
        total = number(first[1]) * number(last[1])
    elif len(ms) == 1:
        total = number(ms[0][1])
    else:
        return None
    dim, scale = unit(ms[-1][2])
    targets = {
        unit(m[1])
        for m in re.finditer(rf"(?<!\w)({UNIT})\b", query)
        if not unit(m[1])[0].startswith("count:")
        or re.search(r"(?:сколько|неше|қанша)\s*$", query[: m.start()])
    }
    if len(targets) > 1 or (targets and next(iter(targets))[0] != dim):
        return None
    target = next(iter(targets), (dim, scale))
    total *= Fraction(scale, target[1])
    parts = [number(r[1]) / 100 if r[1] else number(r[2]) for r in rates]
    if total <= 0 or not all(0 < p < 1 for p in parts):
        return None
    marked = RATE.sub("@", text)
    clauses = [
        s for s in re.split(r"[,;.!?](?!\d)|\b(?:затем|потом|кейін)\b", marked) if "@" in s
    ]
    directions = []
    for s in clauses:
        up, down = bool(re.search(UP, s)), bool(re.search(DOWN, s))
        if up and down or s.count("@") != 1:
            return None
        directions.append(int(up) - int(down))
    if len(directions) != len(parts):
        return None
    p = parts[0]
    if len(parts) == 2:
        if (
            not re.search(
                r"затем|потом|спустя|после|новую|новой|кейін|соң|одан|жаңа баға", text
            )
            or not all(directions)
            or not re.search(r"изначаль|первоначаль|бастапқы|алғашқы", text)
            or re.search(WHOLE, query)
        ):
            return None
        if re.search(
            r"об[ае].*исход|кажд\w*.*начальн|от исходной|от первоначальной|бастапқы бағадан",
            text,
        ):
            return None
        a, b = (p * d for p, d in zip(parts, directions))
        return (
            "sequential",
            total * (1 + a) * (1 + b),
            {"same_base": total * (1 + a + b)},
            target,
        )
    direction = directions[0]
    if re.search(WHOLE, query) and not re.search(LEFT, query):
        if direction and not re.search(
            r"после|стала?|теперь|со скидкой|кейін|болды|қазір", text
        ):
            return None
        if not direction and not re.search(r"составля|приходится|сәйкес|құрай|\s[—=]\s", text):
            return None
        factor = 1 + direction * p if direction else p
        return "inverse", total / factor, {"inverse": total * factor}, target
    if not re.search(
        r"стоимост|цена|цены|стои[лт]|бюджет|масс[а-я]*|всего|зарезервир|первоначаль|изначал|"
        r"было|из них|от этой суммы|\bиз\s+\d|маршрут|длиной|барлығы|массасы|бастапқы|баға|құны|ұзындығы|қоры",
        text,
    ):
        return None
    if re.search(LEFT, query) and (re.search(SPENT, text) or direction < 0):
        cause = "paid" if re.search(r"аванс|внес|опла|уплач|төле", text) else "part_for_left"
        kind = "capacity" if len(ms) == 2 else "remainder"
        return kind, total * (1 - p), {cause: total * p}, target
    if re.search(r"на сколько|қаншаға|нешеуге", query) and direction:
        return "part", total * p, {"left_for_part": total * (1 - p)}, target
    if (
        direction
        and re.search(r"сто[иия]|цен|сумм|баға|құн|теңге|рубл|тенге", query)
        and re.search(r"нов|после|теперь|итог|стала|со скидкой|жаңа|қазір|кейін|болды", query)
    ):
        return (
            "change",
            total * (1 + direction * p),
            {"increase" if direction > 0 else "discount": total * p},
            target,
        )
    if re.search(SPENT, query) and not re.search(LEFT, query) and not direction:
        return "part", total * p, {"left_for_part": total * (1 - p)}, target
    return None


# Шаги зависят от проверенного отношения, а не от текста модельного ответа.
STEPS = {
    "ratio": (
        (
            "Определи полное количество и ту часть, о которой спрашивают.",
            "Раздели размер этой части на целое. Для ответа в процентах переведи дробь в проценты.",
            "Что должно стоять в знаменателе доли и почему?",
        ),
        (
            "Толық шаманы және сұралған бөлікті анықта.",
            "Сол бөлікті бүтінге бөл. Жауап пайызбен сұралса, бөлшекті пайызға айналдыр.",
            "Үлестің бөлімінде қандай шама тұруы керек және неліктен?",
        ),
    ),
    "mixture": (
        (
            "Найди полную массу раствора. Если даны массы вещества и воды, сложи их.",
            "Раздели массу растворённого вещества на массу раствора и вырази долю в процентах.",
            "Какая масса в этой задаче соответствует целому?",
        ),
        (
            "Ерітіндінің толық массасын тап. Зат пен судың массалары берілсе, оларды қос.",
            "Еріген заттың массасын ерітіндінің массасына бөліп, үлесті пайызбен өрнекте.",
            "Бұл есепте қай масса бүтінге сәйкес келеді?",
        ),
    ),
    "part": (
        (
            "Определи, от какого целого берётся доля.",
            "Запиши долю дробью и умножь на неё величину целого.",
            "Как доля и оставшаяся часть вместе восстанавливают целое?",
        ),
        (
            "Үлес қай бүтіннен алынғанын анықта.",
            "Үлесті бөлшекпен жазып, бүтін шаманы сол бөлшекке көбейт.",
            "Берілген үлес пен қалған бөліктен бүтінді қалай табасың?",
        ),
    ),
    "capacity": (
        (
            "Умножь количество одинаковых блоков или упаковок на объём каждого — это полная вместимость.",
            "Вычти занятую долю из единицы и умножь полную вместимость на свободную долю.",
            "Какую долю общей вместимости вместе занимают свободная и занятая части?",
        ),
        (
            "Бірдей бөліктер санын әр бөліктің көлеміне көбейтіп, толық сыйымдылықты тап.",
            "Бірден толған бөліктің үлесін азайтып, бос үлесті толық сыйымдылыққа көбейт.",
            "Бос және толған бөліктердің үлестері қосылғанда не шығады?",
        ),
    ),
    "remainder": (
        (
            "Запиши всю начальную величину в единицах ответа, а указанную долю — дробью.",
            "Вычти эту долю из единицы и умножь начальную величину на оставшуюся долю.",
            "Что получится, если сложить найденный остаток и уже учтённую часть?",
        ),
        (
            "Бастапқы толық шаманы анықтап, берілген үлесті бөлшекпен жаз.",
            "Бірден осы үлесті азайтып, толық шаманы қалған үлеске көбейт.",
            "Қалған бөлік пен бұрын есептелген бөлікті қоссаң, не шығады?",
        ),
    ),
    "change": (
        (
            "Запиши процент изменения дробью и найди величину изменения от начальной суммы.",
            "При повышении прибавь изменение к начальной сумме, при снижении вычти его.",
            "Как определить по условию, больше или меньше прежней должна стать сумма?",
        ),
        (
            "Өзгеріс пайызын бөлшекпен жазып, өзгерісті бастапқы сомадан есепте.",
            "Өскенде өзгерісті бастапқы сомаға қос, кемігенде оны шегер.",
            "Жаңа сома бастапқыдан үлкен не кіші болатынын қалай білесің?",
        ),
    ),
    "inverse": (
        (
            "Определи долю исходного целого, которой соответствует известная величина. "
            "После изменения учти и исходное целое, и прибавку или убыль.",
            "Раздели известную величину на соответствующую долю, чтобы восстановить целое.",
            "Как проверить найденное целое прямым пересчётом?",
        ),
        (
            "Белгілі шама бастапқы бүтіннің қандай үлесіне сәйкес келетінін анықта. "
            "Өзгерістен кейінгі мән берілсе, өсуін не кемуін ескер.",
            "Бүтінді табу үшін белгілі шаманы тиісті үлеске бөл.",
            "Табылған бүтінді бастапқы шарт арқылы қалай тексересің?",
        ),
    ),
    "sequential": (
        (
            "Вырази каждое изменение множителем: при повышении прибавь долю к единице, при снижении вычти.",
            "Примени первый множитель к начальной величине, а второй к уже изменённой.",
            "От какой величины отсчитывается второе изменение?",
        ),
        (
            "Әр өзгерісті көбейткішпен жаз: өскенде үлесті бірге қос, кемігенде бірден азайт.",
            "Бастапқы шамаға бірінші көбейткішті, өзгерген шамаға екіншісін қолдан.",
            "Екінші өзгеріс қай шамадан есептеледі?",
        ),
    ),
}
CAUSE = {
    "solvent": (
        "Такое число получается, если делить массу вещества на массу растворителя. "
        "Долю отсчитывают от всей смеси.",
        "Мұндай сан зат массасын еріткіш массасына бөлгенде шығады. Үлес бүкіл қоспаға қатысты есептеледі.",
    ),
    "reverse": (
        "Такое число получается, если разделить целое на часть. Здесь ищут долю части в целом.",
        "Мұндай сан бүтінді бөлікке бөлгенде шығады. Берілген бөліктің бүтіндегі үлесі сұралған.",
    ),
    "other_share": (
        "Так получается доля второй части. Проверь, какая из частей названа в вопросе.",
        "Мұндай сан екінші бөліктің үлесін көрсетеді. Сұрақта қай бөлік аталғанын тексер.",
    ),
    "ratio": (
        "Так получается доля в виде дроби. Ответ требуется в процентах.",
        "Бұл мән үлесті бөлшек түрінде көрсетеді. Жауап пайызбен сұралған.",
    ),
    "paid": (
        "Так получается уже оплаченная сумма. Чтобы найти долг, нужно вычесть платёж из полной стоимости.",
        "Бұл сан төленген соманы көрсетеді. Қарызды табу үшін толық құннан төленген соманы шегеру керек.",
    ),
    "part_for_left": (
        "Так получается величина указанной части. "
        "В вопросе требуется то, что останется, если убрать её из целого.",
        "Бұл сан берілген үлеске сәйкес бөлікті көрсетеді. "
        "Сұрақта сол бөлікті бүтіннен алып тастағанда қалатын шама сұралған.",
    ),
    "left_for_part": (
        "Так получается остаток после вычитания части. В вопросе требуется сама указанная часть.",
        "Бұл сан бөлікті шегергеннен кейінгі қалдықты көрсетеді. Сұрақта берілген бөліктің өзі сұралған.",
    ),
    "increase": (
        "Так получается только прибавка к исходной сумме. Вопрос относится к полной новой сумме.",
        "Бұл сан бастапқы сомаға қосылған өсімді көрсетеді. Есепте толық жаңа сома сұралған.",
    ),
    "discount": (
        "Так получается только величина скидки. Вопрос относится к цене после снижения.",
        "Бұл сан жеңілдік мөлшерін көрсетеді. Есепте арзандағаннан кейінгі баға сұралған.",
    ),
    "inverse": (
        "Так получается, если умножить известную величину на коэффициент прямого пересчёта. "
        "Для восстановления исходной величины нужно обратное действие.",
        "Бұл сан белгілі шаманы тура есептеудегі коэффициентке көбейткенде шығады. "
        "Бастапқы шаманы табу үшін кері амал қажет.",
    ),
    "same_base": (
        "Такое число получается, если оба изменения отсчитать от первоначальной величины. "
        "У второго изменения уже другое основание.",
        "Екі өзгерісті де бастапқы шамадан есептегенде осындай сан шығады. "
        "Екінші өзгерістің негізі өзгерген.",
    ),
}


def feedback(row: dict) -> dict | None:
    task = (row.get("task") or "").casefold().replace("ё", "е").replace("\u00a0", " ")
    if (
        row.get("language") not in ("ru", "kk")
        or row.get("subject") not in ("math", "chemistry", "informatics", "physics")
        or EXCLUDE.search(task)
    ):
        return None
    setup, query = split_question(task)
    ms = list(MEASURE.finditer(setup))
    rates = list(RATE.finditer(setup))
    residue = RATE.sub("", MEASURE.sub("", setup))
    if not query or re.search(SHARE, setup) or re.search(r"[0-9]", residue + query):
        return None
    result = (
        proportion(setup, query, ms, rates)
        if rates
        else (mixture(setup, query, ms) or ratio(setup, query, ms))
    )
    if not result:
        return None
    kind, expected, errors, target = result
    precision = next((n for pattern, n in PRECISION if re.search(pattern, task)), None)

    def rounded(v):
        if precision is None:
            return v
        factor = 10**precision
        return Fraction((2 * v * factor + 1) // 2, factor)

    gold = observe(row.get("correct_answer"), target)
    student = observe(row.get("student_answer"), target)
    if gold != rounded(expected) or student is None or student < 0:
        return None
    verdict = compare_answers(row)
    if verdict is not None and verdict != (student == gold):
        return None
    lang = int(row["language"] == "kk")
    first, second, question = STEPS[kind][lang]
    if student == gold:
        reasons = {
            "ratio": ("Доля отсчитана от целого.", "Үлес бүтінге қатысты есептелген."),
            "mixture": (
                "Доля рассчитана от полной массы раствора.",
                "Үлес ерітіндінің толық массасынан есептелген.",
            ),
            "part": (
                "Результат соответствует указанной доле целого.",
                "Нәтиже бүтіннің берілген үлесіне сәйкес.",
            ),
            "remainder": (
                "Остаток соответствует дополнению указанной доли до целого.",
                "Қалдық берілген үлестің бүтінге дейінгі толықтауышына сәйкес.",
            ),
            "change": (
                "Получена сумма с учётом изменения цены.",
                "Бағаның өзгерісі жаңа сомада ескерілген.",
            ),
            "sequential": (
                "Второй процент применён к уже изменённой величине.",
                "Екінші пайыз өзгерген шамадан алынған.",
            ),
            "inverse": (
                "Найденное целое при прямом пересчёте даёт известную величину.",
                "Табылған бүтіннен есептегенде берілген шама шығады.",
            ),
        }
        diagnosis = ("Верно. " if not lang else "Дұрыс. ") + reasons[
            "remainder" if kind == "capacity" else kind
        ][lang]
    else:
        causes = [k for k, v in errors.items() if rounded(v) == student]
        if len(causes) != 1:
            return None
        diagnosis = ("Ответ неверный. " if not lang else "Жауабың қате. ") + CAUSE[causes[0]][
            lang
        ]
    return {"diagnosis": diagnosis, "hint_steps": [first, second], "check_question": question}
