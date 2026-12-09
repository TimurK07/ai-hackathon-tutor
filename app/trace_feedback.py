"""Check a diagnosis against a bounded trace of a single assignment loop."""

from __future__ import annotations

import re
from dataclasses import dataclass

from app.leak import reveals_result

_RESERVED = frozenset(("and as assert async await break class continue def del elif else except finally "
                       "for from global if import in is lambda nonlocal not or pass raise return try "
                       "while with yield print range").split())
_NAME = r"[a-z][a-z_]{0,7}"
_INT = r"-?(?:0|[1-9][0-9]{0,5})"
_TERM = rf"(?:{_NAME}|{_INT})"
_ASSIGN = re.compile(rf"({_NAME})\s*=\s*({_TERM})(?:\s*([+*\-])\s*({_TERM}))?")
_AUGMENT = re.compile(rf"({_NAME})\s*([+*\-])=\s*({_TERM})")
_INIT = re.compile(rf"({_NAME})\s*=\s*({_INT})")
_WHILE = re.compile(rf"while\s+({_NAME})\s*(<=|>=|<|>)\s*({_INT}):")
_FOR = re.compile(rf"for\s+({_NAME}|_)\s+in\s+range\(\s*(0|[1-9][0-9]{{0,2}})\s*\):")
_PRINT = re.compile(rf"print\(\s*({_NAME})\s*\)")
_OUTPUT = re.compile(
    r"(?:какое (?:значение|число) (?:будет выведено|выведет программа)|что выведет программа)"
    r"(?: (?:в результате выполнения программы|на python|на экран|в результате выполнения программы на python))*\?|"
    r"(?:python бағдарламасы орындалғанда экранға қандай мән шығарылады|бағдарлама экранға қандай (?:мән|сан) шығарады)\?", re.I)
_COUNTS = {"дважды": 2, "трижды": 3}
_ORDINAL = {"первого": 1, "второго": 2, "третьего": 3, "четвёртого": 4, "пятого": 5}
_RU = re.compile(
    rf"(?:(?:робот|программа|алгоритм) выполняет (?:код|команды):\s*)?({_INIT.pattern});\s*(?:затем\s+)?"
    rf"(дважды|трижды|[0-9]{{1,3}}\s+раз(?:а)?)\s+(?:повторяет|повтори|повторяют)\s*:?[ ]*(.+?)\.\s*"
    rf"чему равно ({_NAME}) после (цикла|(?:[а-яё]+|[0-9]+-го) повторения)\?", re.I)
_KK = re.compile(
    rf"(?:бастапқыда\s+)?({_INIT.pattern});\s*(?:мына )?командалар\s+([0-9]{{1,3}}) рет қайталанады:\s*(.+?)\.\s*"
    rf"циклден кейін ({_NAME}) (?:неге тең|қандай мәнге ие болады)\?", re.I)


@dataclass
class Loop:
    start: dict
    body: list
    target: str
    count: int | None
    condition: tuple | None = None


def _command(line):
    match = _ASSIGN.fullmatch(line)
    if match:
        return match.groups()
    match = _AUGMENT.fullmatch(line)
    if match:
        dest, op, term = match.groups()
        return dest, dest, op, term
    return None


def _read(task, language):
    if "\n" in task:
        lines = task.strip().splitlines()
        if len(lines) > 12 or not _OUTPUT.fullmatch(lines[0].strip()):
            return None
        initial = {}
        i = 1
        while i < len(lines) and (m := _INIT.fullmatch(lines[i])):
            if m[1] in initial:
                return None
            initial[m[1]] = int(m[2])
            i += 1
        if not initial or i >= len(lines) - 2 or not (out := _PRINT.fullmatch(lines[-1])):
            return None
        header = lines[i]
        fixed, cond = _FOR.fullmatch(header), _WHILE.fullmatch(header)
        if not (fixed or cond) or out[1] not in initial:
            return None
        body = []
        for line in lines[i + 1:-1]:
            if not re.fullmatch(r"    \S.*", line):
                return None
            body.append(_command(line[4:]))
        if (fixed and (fixed[1] in initial or fixed[1] in _RESERVED)) or (cond and cond[1] not in initial):
            return None
        return Loop(initial, body, out[1], int(fixed[2]) if fixed else None,
                    (cond[1], cond[2], int(cond[3])) if cond else None)
    m = (_KK if language == "kk" else _RU).fullmatch(" ".join(task.split()))
    if not m:
        return None
    _, name, value, count_text, commands, target, *ordinal = m.groups()
    count = _COUNTS.get(count_text.lower()) or int(count_text.split()[0])
    if target != name:
        return None
    if ordinal and ordinal[0].lower() != "цикла":
        word = ordinal[0].lower().split()[0]
        declared = int(word[:-3]) if re.fullmatch(r"[0-9]+-го", word) else _ORDINAL.get(word)
        if declared != count:
            return None
    commands = re.sub(r"^(?:сначала|алдымен)\s+", "", commands, flags=re.I)
    lines = re.split(r"[,;]\s*(?:(?:затем|потом|содан кейін)\s+)?", commands, flags=re.I)
    return Loop({name: int(value)}, [_command(line.strip()) for line in lines], target, count)


def _trace(loop, body, extra=0, flip=False):
    state = loop.start.copy()

    def value(term):
        return state[term] if term in state else int(term)

    i = 0
    while True:
        if loop.condition:
            name, op, bound = loop.condition
            if flip:
                op = {"<": "<=", "<=": "<", ">": ">=", ">=": ">"}[op]
            current = state[name]
            active = {"<": current < bound, "<=": current <= bound,
                      ">": current > bound, ">=": current >= bound}[op]
        else:
            active = i < loop.count + extra
        if not active:
            return state[loop.target]
        if i >= 256:
            return None
        for dest, left, op, right in body:
            a = value(left)
            if op:
                b = value(right)
                if op == "+":
                    a += b
                elif op == "-":
                    a -= b
                else:
                    a *= b
            if abs(a) > 10**9:
                return None
            state[dest] = a
        i += 1


def _reason(loop, expected, pupil):
    cmds = loop.body
    if not 1 <= len(cmds) <= 4 or any(cmd is None for cmd in cmds) or loop.count is not None and not 1 <= loop.count <= 255:
        return None
    if loop.start.keys() & _RESERVED:
        return None
    for dest, left, _, right in cmds:
        if dest not in loop.start or any(v not in loop.start and not re.fullmatch(_INT, v) for v in (left, right) if v):
            return None
    if _trace(loop, cmds) != expected or pupil == expected:
        return None
    candidates = []
    for i, cmd in enumerate(cmds):
        if _trace(loop, cmds[:i] + cmds[i+1:]) == pupil:
            candidates.append(("skip", cmd))
    for i in range(len(cmds)-1):
        swapped = [*cmds[:i], cmds[i+1], cmds[i], *cmds[i+2:]]
        if _trace(loop, swapped) == pupil:
            candidates.append(("order", None))
    if loop.condition:
        if _trace(loop, cmds, flip=True) == pupil:
            candidates.append(("bound", None))
    else:
        for delta in (-1, 1):
            if _trace(loop, cmds, extra=delta) == pupil:
                candidates.append(("count", delta))
    return candidates[0] if len(candidates) == 1 else None


_CLAIMS = {
    "count": r"итераци\w* (?:раньше|позже|больше|меньше)|на (?:один|одну) (?:проход|повтор|итераци)|"
             r"останов\w* цикл|бір (?:рет|айналым) (?:артық|кем|ерте|кеш)",
    "bound": r"границ\w* цик|нестрогое|строгое неравенство|шекара|қатаң теңсіздік",
    "skip": r"пропустил\w*|не (?:дописал|выполнил|уч[её]л) (?:эту |одну |последнюю )?(?:строку|команду)|өткізіп жібер",
    "order": r"поменял\w* местами|переставил\w*|порядок (?:команд|строк)|орнын ауыстыр|ретін ауыстыр",
}
_GENERIC = re.compile(r"(?:ты ошибся (?:в вычислениях|при вычислении)|сен есептеуде қателестің)[.!]?", re.I)


def _contradicts(text, kind):
    # Preserve both verified diagnoses and claims outside the vocabulary.
    # Changing an endpoint can be described as one more/one fewer iteration.
    possible = {kind, "bound", "count"} if kind in ("bound", "count") else {kind}
    if re.search(r"\bне (?:остановил|пропустил|поменял|переставил)|өткізіп жібермедің|ауыстырмадың", text, re.I):
        return False
    claims = {label for label, pattern in _CLAIMS.items() if re.search(pattern, text, re.I)}
    return bool(claims - possible or _GENERIC.fullmatch(text.strip()))


def correct_trace_feedback(row, answer):
    if answer is None or row.get("subject") != "informatics" or row.get("language") not in ("ru", "kk"):
        return
    task = row.get("task", "")
    if len(task) > 1500 or not all(re.fullmatch(r"-?[0-9]{1,10}", str(row.get(k, ""))) for k in ("correct_answer", "student_answer")):
        return
    loop = _read(task, row["language"])
    reason = _reason(loop, int(row["correct_answer"]), int(row["student_answer"])) if loop else None
    if reason is None:
        return
    kind, cmd = reason
    if not _contradicts(answer.diagnosis, kind):
        return
    kk = row["language"] == "kk"
    if kind == "skip":
        dest, left, op, right = cmd
        line = f"{dest} = {left}" + (f" {op} {right}" if op else "")
        diagnosis = (f"Твоё число получается, если на каждом проходе пропускать команду «{line}».",
                     f"Әр айналымда «{line}» командасын өткізіп жібергенде сенің мәнің шығады.")[kk]
    elif kind == "order":
        diagnosis = ("Твоё число получается, если поменять соседние присваивания местами. Следующая строка уже использует обновлённое значение.",
                     "Қатар тұрған екі меншіктеу командасының орнын ауыстырғанда сенің мәнің шығады. Келесі жол жаңартылған мәнді қолданады.")[kk]
    elif kind == "bound":
        op = loop.condition[1]
        diagnosis = (f"Твоё число получается, если изменить условие на границе цикла. Проверь, выполняется ли условие «{op}» при равенстве.",
                     f"Цикл шекарасындағы шартты өзгерткенде сенің мәнің шығады. Мәндер тең болғанда «{op}» шарты орындала ма?")[kk]
    else:
        change = ("меньше", "кем") if cmd < 0 else ("больше", "артық")
        diagnosis = (f"Твоё число получается, если выполнить на один проход {change[0]}. Сверь число повторений с условием.",
                     f"Циклді шартта көрсетілгеннен бір рет {change[1]} орындағанда сенің мәнің шығады.")[kk]
    if not reveals_result(diagnosis, str(row["correct_answer"]), task):
        answer.diagnosis = diagnosis
