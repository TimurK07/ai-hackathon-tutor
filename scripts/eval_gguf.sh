#!/usr/bin/env bash
# Быстрый замер GGUF-файла на data/check.csv без Docker: поднимает llama-server
# с теми же параметрами, что entrypoint образа, и прогоняет бенч.
#
#   bash scripts/eval_gguf.sh path/to/model.gguf [доп. аргументы бенча]
#
# Числа скорости на ноутбуке — ориентир: официальный замер идёт в контейнере 4 CPU / 8 ГБ.
set -euo pipefail

MODEL="${1:?укажите GGUF}"; shift
[[ -s "$MODEL" ]] || { echo "Файл модели пуст или отсутствует: $MODEL" >&2; exit 1; }
PORT="${PORT:-8091}"
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
PY="${PY:-$ROOT/.venv/bin/python}"
NAME="$(basename "$MODEL" .gguf)"
LOG="${TMPDIR:-/tmp}/llama-$NAME.log"

if curl -s --max-time 1 -o /dev/null "http://127.0.0.1:$PORT/health"; then
  echo "Порт $PORT уже занят. Задайте другой PORT для этого прогона." >&2
  exit 1
fi
llama-server -m "$MODEL" -ngl 0 --host 127.0.0.1 --port "$PORT" -t "${LLAMA_THREADS:-4}" -tb "${LLAMA_THREADS:-4}" -np 1 -c 4096 --cache-ram "${LLAMA_CACHE_RAM:-0}" >"$LOG" 2>&1 &
SERVER=$!
trap 'kill $SERVER 2>/dev/null || true' EXIT
deadline=$((SECONDS + 60))
until curl -fsS --max-time 1 "http://127.0.0.1:$PORT/health" >/dev/null 2>&1; do
  if ! kill -0 "$SERVER" 2>/dev/null || (( SECONDS >= deadline )); then
    tail -n 15 "$LOG" >&2
    echo "Модель не загрузилась. Бенч не запущен." >&2
    exit 1
  fi
  sleep 1
done

cd "$ROOT"
TUTOR_BACKEND=llamacpp LLAMA_URL="http://127.0.0.1:$PORT" FEWSHOT_K="${FEWSHOT_K:-0}" \
  "$PY" -m bench.run_bench --strict-backend --no-report --examples 0 --out "${TMPDIR:-/tmp}/bench-$NAME.json" "$@"

# Время декодирования. Жюри измеряет полное время HTTP-ответа.
awk 'match($0, /tg = +[0-9.]+ t\/s/) {s+=substr($0,RSTART+5,RLENGTH-5); n++}
    END {if (n) printf "llama-server: декодирование в среднем %.1f ток/с по %d ответам\n", s/n, n}' "$LOG"
