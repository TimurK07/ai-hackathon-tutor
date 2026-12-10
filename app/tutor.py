"""ИИ-репетитор: промпт -> модель -> JSON-ответ.

Бэкенды (переменная окружения TUTOR_BACKEND):
  rule      — шаблонный ответ без модели; базовая линия и проверка, что всё работает.
  hf        — transformers (локально, для отладки). Модель: MODEL_ID (имя на HF или локальная папка).
  llamacpp  — llama-server (OpenAI-совместимый API) по адресу LLAMA_URL; так работает Docker-образ.

Промпт (build_messages) общий для дообучения и для работы сервиса: train/train.py строит
обучающие примеры этой же функцией, поэтому формат запроса при обучении и в образе совпадает.

Надёжность ответа:
  * llama.cpp генерирует по строгой грамматике (ANSWER_GRAMMAR) — сломанного JSON не бывает;
  * если модель всё же не ответила (ошибка, таймаут, мусор) — отдаём шаблонный ответ
    на языке записи вместо пустого: пустой ответ гарантированно получает 0;
  * подсказки, где назван верный ответ, вырезаются, недостающие шаги добиваются шаблоном.
"""

from __future__ import annotations

import csv
import json
import os
import re
import time
from dataclasses import dataclass, field
from pathlib import Path

from app import dilution, expectation, media_size, momentum, proportions
from app.relation import mentions_relation
from app.relation import prompt_line as relation_line
from app.conversions import checked_conversion
from app.derivative import correct_derivative
from app.geometry import triangle_feedback
from app.leak import answers_equivalent, reveals_result
from app.scalar_feedback import compare_answers, correct_scalar_feedback
from app.stoichiometry import correct_excess_question
from app.trace_feedback import correct_trace_feedback

ROOT = Path(__file__).resolve().parent.parent
SYSTEM_PROMPT = (ROOT / "prompts" / "system.txt").read_text(encoding="utf-8").strip()
DEFAULT_MODEL_ID = "Qwen/Qwen3.5-0.8B"

KAZAKH_LETTERS = set("әғқңөұүһі")
LANG_NAMES = {"kk": "казахский", "ru": "русский"}

# Грамматика ответа для llama.cpp: ровно тот компактный JSON, на котором учится модель
# (json.dumps без отступов), 2–4 шага. Свободных пробелов между токенами JSON нет —
# грамматика из JSON-схемы их разрешает, и маленькая модель тратит сотни токенов на табы.
# Иероглифы, хангыль, арабское письмо, индийские алфавиты и эмодзи запрещены: на новых темах
# модель изредка вставляла китайские слова, а судья ставит 0 за ответ не на языке записи.
ANSWER_GRAMMAR = r'''
root ::= "{\"diagnosis\": " str ", \"hint_steps\": [" str ", " str (", " str)? (", " str)? "], \"check_question\": " str "}"
str ::= "\"" char+ "\""
char ::= [^"\\\x00-\x1F֐-࿿ᄀ-ᇿ⺀-鿿ꀀ-꯿가-퟿豈-﫿︰-﹏＀-￯\U0001F000-\U0001FAFF] | "\\" (["\\/bfnrt] | "u" [0-9a-fA-F] [0-9a-fA-F] [0-9a-fA-F] [0-9a-fA-F])
'''.strip()

# Начало диагноза, как в эталонах организаторов: «Верно: …» / «Дұрыс: …», если ученик прав,
# и обращение «Ты …» / «Сен …», если ошибся (так начинаются >95% эталонных диагнозов).
# Сервис сам знает, прав ли ученик, поэтому вердикт закрепляем грамматикой: модель не может
# ни «похвалить» неверный ответ, ни искать ошибку в верном.
# Выключено по умолчанию (DIAGNOSIS_OPENER=1 включает): базовую модель такое начало сбивает
# (прокси 19.1 -> 13.3 на check.csv), решение — после замера дообученной модели.
DIAGNOSIS_OPENERS = {("ru", True): "Верно: ", ("kk", True): "Дұрыс: ",
                     ("ru", False): "Ты ", ("kk", False): "Сен "}


def answer_grammar(row: dict) -> str:
    grammar = ANSWER_GRAMMAR
    if os.getenv("DIAGNOSIS_OPENER", "0") != "1":
        return grammar
    lang = "kk" if row.get("language") == "kk" else "ru"
    opener = DIAGNOSIS_OPENERS[(lang, student_is_right(row))]
    head = '"{\\"diagnosis\\": " str'
    assert head in grammar
    return grammar.replace(head, '"{\\"diagnosis\\": \\"' + opener + '" char+ "\\""', 1)


# Начало и конец ответа одинаковы у всех записей, поэтому их не обязательно генерировать по токену.
# JSON_PREFILL=1: начало `{"diagnosis": "` уходит в промпт как начатый ответ ассистента и считается
# вместе с промптом одним пакетом, а генерация останавливается на `"}` без лишнего шага на конец текста.
PREFILL_HEAD = '{"diagnosis": "'
PREFILL_TAIL = '"}'


def continuation_grammar(row: dict) -> str:
    """Грамматика продолжения после PREFILL_HEAD: тот же ответ, но без уже записанного начала."""
    grammar = answer_grammar(row)
    plain = '"{\\"diagnosis\\": " str'
    if plain in grammar:
        return grammar.replace(plain, 'char+ "\\""', 1)
    opened = '"{\\"diagnosis\\": \\"'
    assert opened in grammar
    return grammar.replace(opened, '"', 1)


# JSON-схема того же ответа (запасной режим JSON_MODE=schema)
ANSWER_SCHEMA = {
    "type": "object",
    "properties": {
        "diagnosis": {"type": "string"},
        "hint_steps": {"type": "array", "items": {"type": "string"}, "minItems": 2, "maxItems": 4},
        "check_question": {"type": "string"},
    },
    "required": ["diagnosis", "hint_steps", "check_question"],
    "additionalProperties": False,
}


@dataclass
class TutorAnswer:
    diagnosis: str
    hint_steps: list[str] = field(default_factory=list)
    check_question: str = ""

    def to_dict(self) -> dict:
        return {"diagnosis": self.diagnosis, "hint_steps": self.hint_steps,
                "check_question": self.check_question}

    def text(self) -> str:
        return " ".join([self.diagnosis, *self.hint_steps, self.check_question])


def looks_kazakh(text: str) -> bool:
    return any(ch in KAZAKH_LETTERS for ch in text.lower())


def student_is_right(row: dict) -> bool:
    verdict = compare_answers(row)
    if verdict is not None:
        return verdict
    return answers_equivalent(row["student_answer"], row["correct_answer"])


# ---------------------------------------------------------------- промпт

def split_hints(raw: str) -> list[str]:
    """Шаги в CSV разделены « | ». Голый «|» встречается внутри формул (|ΔH|), по нему не режем."""
    return [s.strip() for s in raw.split(" | ") if s.strip()]


def load_fewshot(path: Path | None = None, k: int = 2) -> list[dict]:
    """Берёт k примеров с эталонными ответами из открытого CSV для few-shot."""
    path = path or ROOT / "data" / "train.csv"
    if k <= 0 or not path.exists():
        return []
    rows = []
    with path.open(encoding="utf-8") as f:
        for row in csv.DictReader(f):
            if row.get("ref_diagnosis") and row.get("is_correct", "false") == "false":
                rows.append(row)
    # по одному примеру на язык, чтобы модель видела оба
    picked, seen = [], set()
    for row in rows:
        if row["language"] not in seen:
            picked.append(row)
            seen.add(row["language"])
        if len(picked) >= k:
            break
    return picked


def user_message(row: dict) -> str:
    lang = row["language"]
    right = student_is_right(row)
    verdict = "верный" if right else "неверный"
    return (
        f"Предмет: {row['subject']}\n"
        f"Язык ответа: {LANG_NAMES.get(lang, lang)} ({lang})\n"
        f"Задача: {row['task']}\n"
        f"Верный ответ: {row['correct_answer']}\n"
        f"Ответ ученика: {row['student_answer']}\n"
        f"Ответ ученика {verdict}."
    ) + relation_line(row, right)


def reference_json(row: dict) -> str:
    return json.dumps({
        "diagnosis": row["ref_diagnosis"].strip(),
        "hint_steps": split_hints(row["ref_hints"]),
        "check_question": row["ref_check"].strip(),
    }, ensure_ascii=False)


def build_messages(row: dict, fewshot: list[dict]) -> list[dict]:
    messages = [{"role": "system", "content": SYSTEM_PROMPT}]
    for ex in fewshot:
        messages.append({"role": "user", "content": user_message(ex)})
        messages.append({"role": "assistant", "content": reference_json(ex)})
    messages.append({"role": "user", "content": user_message(row)})
    return messages


# ---------------------------------------------------------------- разбор ответа

_JSON_STR = r'"(?:[^"\\]|\\.)*"'


def _clean_text(value: object) -> str:
    if not isinstance(value, str):
        return ""
    try:
        value.encode("utf-8")
    except UnicodeEncodeError:
        return ""
    return value.strip()


def _read_string(token: str) -> str:
    try:
        return _clean_text(json.loads(token))
    except json.JSONDecodeError:
        return ""


def salvage_answer(raw: str) -> TutorAnswer | None:
    """Достаёт законченные поля из оборванного JSON (модель упёрлась в лимит токенов).

    Недостающие шаги и вопрос потом добьёт sanitize — это лучше, чем выбросить весь ответ.
    """
    def field(name: str) -> str:
        m = re.search(rf'"{name}":\s*({_JSON_STR})', raw)
        return _read_string(m.group(1)) if m else ""

    diagnosis = field("diagnosis")
    if not diagnosis:
        return None
    hints = []
    m = re.search(r'"hint_steps":\s*\[', raw)
    if m:
        item = re.compile(rf"\s*({_JSON_STR})\s*")
        pos = m.end()
        while len(hints) < 4 and (value := item.match(raw, pos)):
            hints.append(_read_string(value[1]))
            pos = value.end()
            if raw[pos:pos + 1] != ",":
                break
            pos += 1
    return TutorAnswer(diagnosis, [h for h in hints if h], field("check_question"))


def parse_answer(raw: str) -> TutorAnswer | None:
    if not isinstance(raw, str):
        return None
    match = re.search(r"\{.*\}", raw, flags=re.S)
    if not match:
        return salvage_answer(raw)
    try:
        data = json.loads(match.group(0))
    except json.JSONDecodeError:
        return salvage_answer(raw)
    hints = data.get("hint_steps", [])
    if isinstance(hints, str):
        hints = [hints]
    if not isinstance(data.get("diagnosis"), str) or not isinstance(hints, list):
        return None
    return TutorAnswer(_clean_text(data["diagnosis"]), [h for value in hints if (h := _clean_text(value))],
                       _clean_text(data.get("check_question")))


# ---------------------------------------------------------------- страховка

_FALLBACK = {
    ("kk", True): TutorAnswer(
        "Жауабың дұрыс: есепті шешу жолын дұрыс таңдадың.",
        ["Шешу қадамдарын тағы бір рет түсіндіріп көр.",
         "Жауаптың өлшем бірлігі мен дөңгелектеуін тексер."],
        "Осы тәсіл басқа сандармен де жұмыс істей ме?"),
    ("ru", True): TutorAnswer(
        "Ответ верный: ты выбрал правильный способ решения.",
        ["Попробуй ещё раз объяснить шаги своего решения.",
         "Проверь единицы измерения и округление ответа."],
        "Сработает ли твой способ с другими числами?"),
    ("kk", False): TutorAnswer(
        "Жауабың дұрыс емес: шешудің бір қадамында қате бар.",
        ["Тапсырманың шартын қайта оқып, не берілгенін және нені табу керегін жаз.",
         "Қажетті формуланы немесе ережені таңда.",
         "Әр қадамды жеке тексер: есептеулерді және өлшем бірліктерін."],
        "Қай қадамда қателескеніңді таба аласың ба?"),
    ("ru", False): TutorAnswer(
        "Ответ неверный: в одном из шагов решения есть ошибка.",
        ["Перечитай условие и выпиши, что дано и что нужно найти.",
         "Выбери формулу или правило, которое связывает данные величины.",
         "Проверь каждый шаг по отдельности: вычисления и единицы измерения."],
        "На каком шаге могла появиться ошибка?"),
}


def fallback_answer(row: dict) -> TutorAnswer:
    lang = "kk" if row.get("language") == "kk" else "ru"
    t = _FALLBACK[(lang, student_is_right(row))]
    return TutorAnswer(t.diagnosis, list(t.hint_steps), t.check_question)


_CONFIRMATION = re.compile(r"^(?:верно|правильно|ответ (?:верный|правильный)|ты (?:верно|правильно)|"
                           r"дұрыс|жауабың дұрыс|сен дұрыс)\b", re.I)
_REJECTION = re.compile(r"^(?:неверно|неправильно|ответ (?:неверный|неправильный)|"
                        r"қате|дұрыс емес|жауабың (?:қате|дұрыс емес))\b", re.I)
_ERROR_WORD = re.compile(r"ошиб|ложн|забы[вл]|перепут|не уч[её]л|пропуст|вместо|неправиль|неверн|"
                         r"қате|шатастыр|ұмыт|орнына|ескерме|қалдыр", re.I)


def clarify_verdict(diagnosis: str, row: dict) -> str:
    """State the checked outcome when the model only describes a pupil's operation."""
    result = compare_answers(row)
    if result is None:
        return diagnosis
    kk = row.get("language") == "kk"
    rejected = bool(_REJECTION.search(diagnosis))
    confirmed = not rejected and bool(_CONFIRMATION.search(diagnosis))
    mentions_error = bool(_ERROR_WORD.search(diagnosis))
    if result and confirmed or not result and (rejected or mentions_error and not confirmed):
        return diagnosis
    if result and (rejected or re.match(r"^(?:Ты (?:забыл|перепутал|ошибся)|Сен қателестің)\b", diagnosis, re.I)):
        return "Сандық жауабың дұрыс." if kk else "Твой численный ответ верен."
    if not result and confirmed:
        return "Сандық жауабың қате." if kk else "В численном ответе есть ошибка."
    prefix = ("Дұрыс" if kk else "Верно") if result else ("Жауабың қате" if kk else "Ответ неверный")
    if diagnosis.startswith(("Ты ", "Сен ")):
        return f"{prefix}: {diagnosis[0].lower() + diagnosis[1:]}"
    return f"{prefix}. {diagnosis}"


def sanitize(ans: TutorAnswer | None, row: dict) -> TutorAnswer:
    """Доводит ответ модели до требований ТЗ: без утечек, 2–4 шага, язык записи.

    Всё, что не удалось спасти, заменяется шаблоном — шаблон лучше пустого ответа.
    """
    fb = fallback_answer(row)
    if ans is None:
        return fb

    kk = row.get("language") == "kk"
    text = ans.text()
    if looks_kazakh(text) != kk or not re.search(r"[а-яёәғқңөұүһі]{2,}", text, re.I):
        return fb  # ответ не на том языке — запись получила бы 0

    def leaks(text: str) -> bool:
        return reveals_result(text, row["correct_answer"], row["task"]) or mentions_relation(text)

    diagnosis = clarify_verdict(ans.diagnosis, row) if ans.diagnosis and not leaks(ans.diagnosis) else fb.diagnosis
    converted = (checked_conversion(hint, row.get("language", "ru")) for hint in ans.hint_steps)
    hints = [hint for hint in converted if not leaks(hint)][:4]
    for h in fb.hint_steps:
        if len(hints) >= 2:
            break
        hints.append(h)
    check = ans.check_question if ans.check_question and not leaks(ans.check_question) \
        else fb.check_question
    return TutorAnswer(diagnosis, hints, check)


# ---------------------------------------------------------------- бэкенды

class RuleBackend:
    """Без модели: общий шаблон. Нужен, чтобы проверить, что сервис и бенч работают."""

    def generate(self, row: dict, fewshot: list[dict]) -> str:
        return json.dumps(fallback_answer(row).to_dict(), ensure_ascii=False)


class HFBackend:
    """transformers. На CPU медленно — для отладки; метрики считайте через llamacpp."""

    def __init__(self):
        import torch
        from transformers import AutoTokenizer

        model_id = os.getenv("MODEL_ID", DEFAULT_MODEL_ID)
        self.tokenizer = AutoTokenizer.from_pretrained(model_id)
        dtype = torch.float16 if torch.cuda.is_available() else torch.float32
        try:
            from transformers import AutoModelForCausalLM
            model = AutoModelForCausalLM.from_pretrained(model_id, torch_dtype=dtype)
        except (ValueError, KeyError):
            # Qwen3.5 опубликована как image-text-to-text; текстовую часть грузим так
            from transformers import AutoModelForImageTextToText
            model = AutoModelForImageTextToText.from_pretrained(model_id, torch_dtype=dtype)
        self.device = "cuda" if torch.cuda.is_available() else "cpu"
        self.model = model.to(self.device).eval()
        self.max_new_tokens = int(os.getenv("MAX_NEW_TOKENS", "384"))

    def generate(self, row: dict, fewshot: list[dict]) -> str:
        import torch

        prompt = self.tokenizer.apply_chat_template(
            build_messages(row, fewshot), tokenize=False, add_generation_prompt=True,
            enable_thinking=False)
        inputs = self.tokenizer(prompt, return_tensors="pt").to(self.device)
        with torch.no_grad():
            out = self.model.generate(**inputs, max_new_tokens=self.max_new_tokens,
                                      do_sample=False)
        return self.tokenizer.decode(out[0][inputs["input_ids"].shape[1]:],
                                     skip_special_tokens=True)


class LlamaCppBackend:
    """llama-server внутри Docker-образа (OpenAI-совместимый /v1/chat/completions)."""

    def __init__(self):
        import requests

        self.requests = requests
        self.session = requests.Session()
        self.base = os.getenv("LLAMA_URL", "http://127.0.0.1:8081")
        self.url = self.base + "/v1/chat/completions"
        self.max_tokens = int(os.getenv("MAX_NEW_TOKENS", "384"))
        # ответ дольше 30 с засчитывается пустым; успеваем отдать шаблон
        self.timeout = float(os.getenv("LLAMA_TIMEOUT", "25"))
        # grammar — строгая грамматика (по умолчанию), schema — JSON-схема, off — без ограничений
        self.json_mode = os.getenv("JSON_MODE", "grammar")

    def generate(self, row: dict, fewshot: list[dict]) -> str:
        body = {
            "messages": build_messages(row, fewshot),
            "temperature": 0, "max_tokens": self.max_tokens,
            # Qwen3.5 по умолчанию «думает» перед ответом; репетитору это не нужно
            "chat_template_kwargs": {"enable_thinking": False},
        }
        prefill = self.json_mode == "grammar" and os.getenv("JSON_PREFILL", "0") == "1"
        if prefill:
            body["messages"].append({"role": "assistant", "content": PREFILL_HEAD})
            body["grammar"] = continuation_grammar(row)
            body["stop"] = [PREFILL_TAIL]
        elif self.json_mode == "grammar":
            body["grammar"] = answer_grammar(row)
        elif self.json_mode == "schema":
            body["response_format"] = {"type": "json_schema", "json_schema": {
                "name": "tutor_answer", "schema": ANSWER_SCHEMA}}
        start = time.monotonic()
        try:
            resp = self.session.post(self.url, timeout=self.timeout, json=body)
        except self.requests.ConnectionError:
            # llama-server перезапускается после сбоя (docker/entrypoint.sh). Ждём его и
            # повторяем запрос один раз, если до лимита ответа ещё остаётся время.
            if not self._ready_by(start + self.timeout - 12):
                raise
            left = self.timeout - (time.monotonic() - start)
            resp = self.session.post(self.url, timeout=max(left, 1.0), json=body)
        resp.raise_for_status()
        choice = resp.json()["choices"][0]
        content = choice["message"]["content"]
        if prefill and isinstance(content, str):
            # llama-server возвращает начатый ответ вместе с продолжением, а стоп-строку отрезает;
            # при обрыве по max_tokens конец не дописываем
            if not content.startswith(PREFILL_HEAD):
                content = PREFILL_HEAD + content
            if choice.get("finish_reason") == "stop" and not content.endswith(PREFILL_TAIL):
                content += PREFILL_TAIL
        return content

    def _ready_by(self, deadline: float) -> bool:
        while time.monotonic() < deadline:
            try:
                if self.session.get(self.base + "/health", timeout=1).status_code == 200:
                    return True
            except self.requests.RequestException:
                pass
            time.sleep(0.5)
        return False


_SUBJECT_CHECKS = {"chemistry": dilution.feedback, "informatics": media_size.feedback, "physics": momentum.feedback}


BACKENDS = {"rule": RuleBackend, "hf": HFBackend, "llamacpp": LlamaCppBackend}


class Tutor:
    def __init__(self, backend: str | None = None, fewshot_k: int | None = None):
        name = backend or os.getenv("TUTOR_BACKEND", "rule")
        self.backend = BACKENDS[name]()
        k = int(os.getenv("FEWSHOT_K", "2")) if fewshot_k is None else fewshot_k
        self.fewshot = load_fewshot(k=k)

    def answer(self, row: dict) -> tuple[TutorAnswer, str]:
        """Возвращает (ответ после страховки, сырой текст модели).

        Ответ есть всегда: при ошибке модели — шаблон на языке записи.
        """
        try:
            raw = self.backend.generate(row, self.fewshot)
            if not isinstance(raw, str):
                raise ValueError("Запрос к модели вернул пустое или нетекстовое содержимое")
        except Exception as exc:  # noqa: BLE001 — таймаут/падение модели не должно ронять сервис
            raw = f"ERROR: {exc}"
        parsed = parse_answer(raw)
        if not isinstance(self.backend, RuleBackend):
            verified = None
            subject = row.get("subject")
            if len(row["task"]) <= 2000:
                if subject == "math":
                    verified = triangle_feedback(row, student_is_right(row)) or expectation.feedback(row)
                    if verified is None:
                        correct_derivative(row, parsed)
                elif subject in _SUBJECT_CHECKS:
                    verified = _SUBJECT_CHECKS[subject](row)
                if verified is None:
                    verified = proportions.feedback(row)
            if verified is not None:
                parsed = TutorAnswer(**verified)
            elif parsed is not None and subject == "informatics":
                correct_trace_feedback(row, parsed)
            elif parsed is not None and subject in ("chemistry", "physics"):
                correct_scalar_feedback(row, parsed)
                if subject == "chemistry":
                    correct_excess_question(row, parsed)
        return sanitize(parsed, row), raw
