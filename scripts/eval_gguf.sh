#!/usr/bin/env bash
# Быстрый замер GGUF-файла на data/check.csv без Docker: поднимает llama-server
# с теми же параметрами, что entrypoint образа, и прогоняет бенч.
#
#   bash scripts/eval_gguf.sh path/to/model.gguf [доп. аргументы бенча]
#
# Числа скорости на ноутбуке — ориентир: официальный замер идёт в контейнере 4 CPU / 8 ГБ.
set -euo pipefail

MODEL="${1:?укажите GGUF}"; shift
PORT="${PORT:-8091}"
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
PY="${PY:-$ROOT/.venv/bin/python}"
NAME="$(basename "$MODEL" .gguf)"
LOG="${TMPDIR:-/tmp}/llama-$NAME.log"

llama-server -m "$MODEL" --host 127.0.0.1 --port "$PORT" -t "${LLAMA_THREADS:-4}" -tb "${LLAMA_THREADS:-4}" -np 1 -c 4096 >"$LOG" 2>&1 &
SERVER=$!
trap 'kill $SERVER 2>/dev/null || true' EXIT
for _ in $(seq 1 60); do
  curl -sf "http://127.0.0.1:$PORT/health" >/dev/null && break
  sleep 1
done

cd "$ROOT"
TUTOR_BACKEND=llamacpp LLAMA_URL="http://127.0.0.1:$PORT" FEWSHOT_K="${FEWSHOT_K:-0}" \
  "$PY" -m bench.run_bench --examples 0 --out "${TMPDIR:-/tmp}/bench-$NAME.json" "$@"

# скорость генерации по логу llama-server (так её и меряет жюри: токены / время)
grep -oE 'tg = +[0-9.]+ t/s' "$LOG" | awk '{s+=$3; n++} END {if (n) printf "llama-server: генерация в среднем %.1f ток/с по %d ответам\n", s/n, n}'
