#!/usr/bin/env bash
# Слитая HF-модель -> GGUF для llama.cpp: bf16 и квантованные варианты.
#
#   bash train/build_gguf.sh <папка слитой модели> [папка для GGUF]
#
# Конвертер и llama-quantize — той же версии llama.cpp, что в базовом образе организатора
# (LLAMA_TAG=b13075), чтобы файл гарантированно открывался в образе.
# Квантование с imatrix: матрица важности считается на обучающих диалогах репетитора,
# это заметно сберегает качество на 4–5 битах.
set -euo pipefail

MERGED="${1:?укажите папку слитой модели}"
OUT="${2:-gguf}"
LLAMA_TAG="${LLAMA_TAG:-b13075}"
QUANTS="${QUANTS:-Q8_0 Q6_K Q5_K_M Q4_K_M}"
IMATRIX="${IMATRIX:-1}"
WORK="${WORK:-/tmp/llama-${LLAMA_TAG}}"
ROOT="$(cd "$(dirname "$0")/.." && pwd)"

mkdir -p "$OUT" "$WORK"

# 1. конвертер (python) закреплённой версии
if [ ! -d "$WORK/src" ]; then
  git clone -q --depth 1 --branch "$LLAMA_TAG" https://github.com/ggml-org/llama.cpp "$WORK/src"
fi
pip install -q --no-deps "$WORK/src/gguf-py"
pip install -q sentencepiece protobuf

python "$WORK/src/convert_hf_to_gguf.py" "$MERGED" --outtype bf16 --outfile "$OUT/model-bf16.gguf"

# 2. бинарники llama.cpp: готовая CPU-сборка под Linux (как в базовом образе) или локальные
BIN=""
if [ "$(uname -s)" = "Linux" ]; then
  if [ ! -d "$WORK/bin" ]; then
    mkdir -p "$WORK/bin"
    curl -fsSL "https://github.com/ggml-org/llama.cpp/releases/download/${LLAMA_TAG}/llama-${LLAMA_TAG}-bin-ubuntu-x64.tar.gz" \
      | tar xz -C "$WORK/bin"
  fi
  BIN="$(dirname "$(find "$WORK/bin" -type f -name llama-quantize | head -n1)")"
  export LD_LIBRARY_PATH="$BIN:${LD_LIBRARY_PATH:-}"
  chmod +x "$BIN"/*
fi
quantize="${BIN:+$BIN/}llama-quantize"
imatrix="${BIN:+$BIN/}llama-imatrix"

# 3. imatrix на диалогах репетитора
IMX_ARGS=()
if [ "$IMATRIX" = "1" ]; then
  python "$ROOT/train/calib_text.py" --tokenizer "$MERGED" --out "$OUT/calib.txt"
  "$imatrix" -m "$OUT/model-bf16.gguf" -f "$OUT/calib.txt" -o "$OUT/imatrix.gguf" \
    -c 512 -t "$(nproc 2>/dev/null || sysctl -n hw.ncpu)" --no-ppl 2>&1 | tail -n 3
  IMX_ARGS=(--imatrix "$OUT/imatrix.gguf")
fi

# 4. квантование
for q in $QUANTS; do
  if [ "$q" = "Q8_0" ]; then
    "$quantize" "$OUT/model-bf16.gguf" "$OUT/model-$q.gguf" "$q" 2>&1 | tail -n 1
  else
    "$quantize" "${IMX_ARGS[@]}" "$OUT/model-bf16.gguf" "$OUT/model-$q.gguf" "$q" 2>&1 | tail -n 1
  fi
done

ls -lh "$OUT"
