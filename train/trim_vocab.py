"""Урезает словарь GGUF-модели до токенов, которые нужны репетитору.

У Qwen3.5-0.8B выходной слой общий с эмбеддингами (`token_embd.weight`) и считает
логиты для всех 248 320 токенов на каждом шаге генерации. Это треть весов, которые
читаются на каждый токен ответа, хотя большая часть словаря — китайский, японский,
арабский, длинные английские слова и код. Репетитору нужны:

1. токены обучающих данных: промпт сервиса и эталонный JSON каждой записи
   `data/train.csv` и `data/synth_train.csv` в том же шаблоне чата, что и при обучении;
2. токены из русских и казахских букв, греческих букв, цифр, знаков и символов Юникода;
   латиница до четырёх букв подряд (формулы, единицы, переменные) с одним знаком перед
   ней, как «(X»; ключевые слова и частые имена из кода школьных задач. Длинных английских
   слов в словаре нет, поэтому модель не может вставить их в русский или казахский ответ;
3. 256 байтовых токенов и все служебные токены;
4. «предки» всех оставленных токенов по слияниям BPE. Тогда токенизатор разбивает
   любой текст из оставленных токенов так же, как исходный.

Строки `token_embd.weight` копируются байт в байт, остальные тензоры не меняются.
Логиты оставленных токенов совпадают с исходной моделью, и жадная генерация даёт тот
же ответ, пока исходная модель выбирает оставленные токены. Проверка — сравнение
ответов двух моделей в одинаковых условиях.

    python -m train.trim_vocab model-Q4_K_M-E4.gguf model.gguf
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import os
import sys
import unicodedata
from pathlib import Path

import numpy as np
from gguf import GGUFReader, GGUFValueType, GGUFWriter

ROOT = Path(__file__).resolve().parent.parent
TRAIN_FILES = ("data/train.csv", "data/synth_train.csv")
HF_REPO = "Qwen/Qwen3.5-0.8B"
HF_REVISION = "2fc06364715b967f1860aea9cf38778875588b17"
EMBEDDING = "token_embd.weight"
ROW_MULTIPLE = 64  # число строк кратно 64: те же ядра умножения, что и у полного слоя

NORMAL = 1
CYRILLIC = set("АБВГДЕЁЖЗИЙКЛМНОПРСТУФХЦЧШЩЪЫЬЭЮЯабвгдеёжзийклмнопрстуфхцчшщъыьэюя"
               "ӘәҒғҚқҢңӨөҰұҮүҺһІі")
LATIN = set("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz")
GREEK = {chr(c) for c in range(0x391, 0x3CA) if unicodedata.category(chr(c)).startswith("L")}
# буквы-обозначения вне этих алфавитов: показатель степени, микро, литр, ангстрем, ом
LETTER_SIGNS = set("ⁿµℓÅΩ")
# знаки препинания, символы, цифры, пробелы, диакритика, управляющие и невидимые символы
SIGN_CATEGORIES = ("P", "S", "N", "Z", "M", "Cc", "Cf")
MAX_LATIN_RUN = 4
# Слова, которые встречаются в школьных задачах по информатике и физике длиннее
# четырёх латинских букв: ключевые слова и функции Python, Pascal, C++, SQL, таблиц,
# частые имена переменных и обозначения единиц. Каждое берётся в нескольких написаниях.
EXTRA_WORDS = """
False None True and assert break class continue def del elif else except finally for from
global import lambda nonlocal not pass raise return try while with yield print input int
float str bool list dict set tuple range len sum min max abs round sorted reversed enumerate
zip map filter open append extend insert remove pop index count split join strip upper lower
replace format isdigit isalpha math sqrt pow random randint floor ceil string
program var begin end integer real boolean char array of procedure function then do to
downto repeat until writeln readln write read mod div const type record
include iostream using namespace std main cout cin endl void double vector
SELECT FROM WHERE AND OR NOT ORDER BY GROUP HAVING COUNT SUM AVG MIN MAX INSERT INTO VALUES
UPDATE SET DELETE CREATE TABLE JOIN LIKE DISTINCT LIMIT AVERAGE COUNTIF ROUND
result total number numbers matrix value values key keys item items node nodes graph tree
path edge start stop step answer text name age data temp flag found left right mid low high
fib fibonacci factorial binary decimal octal bits bytes byte word words line lines file files
hello world test Python Pascal Basic Java JavaScript Excel HTML URL HTTP HTTPS Kbit Mbit Gbit
Kbyte Mbyte Gbyte kHz MHz GHz kPa MPa kWh mmol counter length letters digits maximum minimum
prime primes student students grade grades score scores price prices amount
""".split()


def _byte_decoder() -> dict[str, int]:
    """Обратное отображение GPT-2: символ токена → байт."""
    bs = list(range(ord("!"), ord("~") + 1)) + list(range(ord("¡"), ord("¬") + 1)) \
        + list(range(ord("®"), ord("ÿ") + 1))
    cs = bs[:]
    n = 0
    for b in range(256):
        if b not in bs:
            bs.append(b)
            cs.append(256 + n)
            n += 1
    return {chr(c): b for b, c in zip(bs, cs)}


BYTE_DECODER = _byte_decoder()


def token_text(token: str) -> str | None:
    """Текст токена или None, если токен — часть многобайтного символа."""
    try:
        return bytes(BYTE_DECODER[ch] for ch in token).decode("utf-8")
    except (KeyError, UnicodeDecodeError):
        return None


def is_sign(ch: str) -> bool:
    return ch in LETTER_SIGNS or unicodedata.category(ch).startswith(SIGN_CATEGORIES)


def allowed_text(text: str) -> bool:
    """Русские и казахские слова, греческие буквы, знаки, символы и короткая латиница.

    Латиница — одной последовательностью до четырёх букв, без кириллицы и с не более
    чем одним знаком перед ней.
    """
    if not text:
        return False
    cyrillic = latin = False
    run = longest = 0
    for ch in text:
        if ch in LATIN:
            latin = True
            run += 1
            longest = max(longest, run)
            continue
        run = 0
        if ch in CYRILLIC:
            cyrillic = True
        elif ch not in GREEK and not is_sign(ch):
            return False
    if not latin:
        return True
    if cyrillic or longest > MAX_LATIN_RUN:
        return False
    stripped = text.lstrip(" ")
    head = 0
    while head < len(stripped) and stripped[head] not in LATIN:
        head += 1
    word = stripped[head:].rstrip()
    return head <= 1 and all(ch in LATIN for ch in word)


def closure(kept: set[str], parents: dict[str, tuple[str, str]]) -> set[str]:
    """Добавляет к токенам всех предков по слияниям BPE."""
    out: set[str] = set()
    stack = list(kept)
    while stack:
        token = stack.pop()
        if token in out:
            continue
        out.add(token)
        if token in parents:
            stack.extend(parents[token])
    return out


def merge_parents(merges: list[str]) -> dict[str, tuple[str, str]]:
    parents: dict[str, tuple[str, str]] = {}
    for merge in merges:
        left, right = merge.split(" ", 1)
        parents.setdefault(left + right, (left, right))
    return parents


def filter_merges(merges: list[str], kept: set[str]) -> list[str]:
    out = []
    for merge in merges:
        left, right = merge.split(" ", 1)
        if left in kept and right in kept and left + right in kept:
            out.append(merge)
    return out


def select_tokens(tokens: list[str], types: list[int], merges: list[str],
                  data_tokens: set[str]) -> list[int]:
    """Номера оставляемых токенов в исходном порядке."""
    index = {t: i for i, t in enumerate(tokens)}
    missing = sorted(t for t in data_tokens if t not in index)
    if missing:
        raise ValueError(f"токенов данных нет в словаре GGUF: {missing[:5]}")
    kept = set(data_tokens)
    for token, kind in zip(tokens, types):
        if kind != NORMAL or len(token) == 1:
            kept.add(token)
        elif (text := token_text(token)) is not None and allowed_text(text):
            kept.add(token)
    parents = merge_parents(merges)
    kept = closure(kept, parents)
    # Добиваем до кратного числа строк обрывками многобайтных символов (не текст), оба
    # предка которых уже оставлены: модель репетитора их не выбирает.
    for token in tokens:
        if len(kept) % ROW_MULTIPLE == 0:
            break
        if (token not in kept and token in parents and token_text(token) is None
                and all(p in kept for p in parents[token])):
            kept.add(token)
    if len(kept) % ROW_MULTIPLE:
        raise RuntimeError("не удалось выровнять число строк")
    return sorted(index[t] for t in kept)


def render_examples(files: list[Path]) -> list[str]:
    """Промпт сервиса и эталон каждой обучающей записи — как в train/train.py."""
    os.environ["RELATION_HINT"] = "1"
    sys.path.insert(0, str(ROOT))
    import app.relation
    from app.tutor import build_messages, reference_json

    app.relation.ENABLED = True  # финальная модель обучена с --relation-hint
    texts = []
    for path in files:
        with open(path, encoding="utf-8") as f:
            for row in csv.DictReader(f):
                if not row.get("ref_diagnosis"):
                    continue
                prompt = "".join(f"<|im_start|>{m['role']}\n{m['content'].strip()}<|im_end|>\n"
                                 for m in build_messages(row, []))
                texts.append(prompt + "<|im_start|>assistant\n<think>\n\n</think>\n\n"
                             + reference_json(row) + "<|im_end|>\n")
    for word in EXTRA_WORDS:
        for form in {word, word.lower(), word.capitalize(), word.upper()}:
            texts += [form, " " + form, "(" + form, "." + form]
    return texts


def data_token_strings(tokenizer_path: str, texts: list[str]) -> set[str]:
    from tokenizers import Tokenizer

    tok = Tokenizer.from_file(tokenizer_path)
    out: set[str] = set()
    for encoding in tok.encode_batch(texts, add_special_tokens=False):
        out.update(encoding.tokens)
    return out


def trim(src: Path, dst: Path, data_tokens: set[str]) -> dict:
    reader = GGUFReader(src)
    fields = reader.fields
    tokens = fields["tokenizer.ggml.tokens"].contents()
    types = fields["tokenizer.ggml.token_type"].contents()
    merges = fields["tokenizer.ggml.merges"].contents()
    keep = select_tokens(tokens, types, merges, data_tokens)
    remap = {old: new for new, old in enumerate(keep)}
    kept_tokens = [tokens[i] for i in keep]
    replace = {
        "tokenizer.ggml.tokens": [kept_tokens, GGUFValueType.STRING],
        "tokenizer.ggml.token_type": [[types[i] for i in keep], GGUFValueType.INT32],
        "tokenizer.ggml.merges": [filter_merges(merges, set(kept_tokens)), GGUFValueType.STRING],
    }
    for name, field in fields.items():
        if name.startswith("tokenizer.ggml.") and name.endswith("_token_id"):
            old = int(field.contents())
            if old not in remap:
                raise ValueError(f"{name}={old} выпал из словаря")
            replace[name] = [remap[old], None]

    arch = fields["general.architecture"].contents()
    writer = GGUFWriter(dst, arch=arch, endianess=reader.endianess)
    if "general.alignment" in fields:
        writer.data_alignment = int(fields["general.alignment"].contents())
    for name, field in fields.items():
        if name == "general.architecture" or name.startswith("GGUF."):
            continue
        vtype = field.types[0]
        sub_type = field.types[-1] if vtype == GGUFValueType.ARRAY else None
        value = field.contents()
        if name in replace:
            value, new_sub = replace[name]
            sub_type = new_sub or sub_type
        writer.add_key_value(name, value, vtype, sub_type=sub_type)

    rows = np.asarray(keep, dtype=np.int64)
    tensors = []
    for tensor in reader.tensors:
        data = tensor.data
        if tensor.name == EMBEDDING:
            if data.shape[0] != len(tokens):
                raise ValueError(f"{EMBEDDING}: {data.shape[0]} строк, токенов {len(tokens)}")
            data = np.ascontiguousarray(data[rows])
        elif len(tokens) in data.shape:
            raise ValueError(f"{tensor.name} зависит от размера словаря, такой случай не поддержан")
        tensors.append((tensor, data))
        writer.add_tensor_info(tensor.name, data.shape, data.dtype, data.nbytes, tensor.tensor_type)
    writer.write_header_to_file()
    writer.write_kv_data_to_file()
    writer.write_ti_data_to_file()
    for _, data in tensors:
        writer.write_tensor_data(data)
    writer.close()
    return {"tokens_before": len(tokens), "tokens_after": len(keep),
            "merges_before": len(merges), "merges_after": len(replace["tokenizer.ggml.merges"][0])}


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(2**20), b""):
            digest.update(block)
    return digest.hexdigest()


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("src", type=Path)
    ap.add_argument("dst", type=Path)
    ap.add_argument("--tokenizer", help="tokenizer.json базовой модели; по умолчанию — "
                    f"{HF_REPO}@{HF_REVISION[:7]} из Hugging Face")
    ap.add_argument("--data", nargs="+", default=list(TRAIN_FILES))
    args = ap.parse_args()

    tokenizer = args.tokenizer
    if tokenizer is None:
        from huggingface_hub import hf_hub_download

        tokenizer = hf_hub_download(HF_REPO, "tokenizer.json", revision=HF_REVISION)
    texts = render_examples([ROOT / f if not Path(f).is_absolute() else Path(f) for f in args.data])
    data_tokens = data_token_strings(tokenizer, texts)
    stats = trim(args.src, args.dst, data_tokens)
    before, after = args.src.stat().st_size, args.dst.stat().st_size
    print(f"текстов {len(texts)}, токенов в данных {len(data_tokens)}")
    print(f"словарь {stats['tokens_before']} → {stats['tokens_after']}, "
          f"слияний {stats['merges_before']} → {stats['merges_after']}")
    print(f"размер {before / 2**20:.1f} → {after / 2**20:.1f} МБ")
    print(f"{sha256(args.dst)}  {args.dst.name}")


if __name__ == "__main__":
    main()
