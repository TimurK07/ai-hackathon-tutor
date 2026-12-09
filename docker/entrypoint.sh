#!/usr/bin/env bash
# Запускает llama-server с моделью и HTTP-сервис репетитора на порту 8000.
set -euo pipefail

if [ ! -f "${MODEL_PATH}" ]; then
  if [ -n "${BASE_MODEL_PATH:-}" ] && [ -f "${BASE_MODEL_PATH}" ]; then
    echo "Нет ${MODEL_PATH} — запускаю базовую модель без дообучения (${BASE_MODEL_PATH})" >&2
    MODEL_PATH="${BASE_MODEL_PATH}"
  else
    echo "Нет модели ${MODEL_PATH}: положите GGUF-файл в models/model.gguf (см. README)" >&2
    exit 1
  fi
fi

LLAMA_BIN="${LLAMA_BIN:-/app/llama-server}"
command -v "${LLAMA_BIN}" >/dev/null 2>&1 || LLAMA_BIN="$(command -v llama-server)"

# Жюри шлёт запросы строго по одному: один слот (-np 1) отдаёт все потоки одному ответу,
# а общий префикс (системный промпт) остаётся в KV-кэше слота между запросами.
# Кэш промптов в RAM (--cache-ram) выключен: каждая новая задача отбрасывает больше
# половины контекста слота, и сервер сохранял бы прошлый промпт в RAM. По умолчанию
# этот кэш растёт до 8 ГБ, то есть до лимита контейнера, и примерно через 180 запросов
# llama-server погибает от нехватки памяти. Повторно эти промпты всё равно не нужны.
# Если llama-server всё же завершится (нехватка памяти, сбой на редком входе), цикл
# запускает его снова: модель грузится за несколько секунд, и следующие задачи опять
# получают ответы модели, а не резервные шаблоны.
(
  set +e
  while true; do
    "${LLAMA_BIN}" -m "${MODEL_PATH}" --host 127.0.0.1 --port 8081 \
      -t "${LLAMA_THREADS}" -tb "${LLAMA_THREADS}" -np 1 -c 4096 \
      --cache-ram "${LLAMA_CACHE_RAM:-0}" --log-disable
    echo "llama-server завершился с кодом $?, перезапуск" >&2
    sleep 1
  done
) &
llama_pid=$!

# ждём, пока модель загрузится (лимит по ТЗ — 60 секунд)
deadline=$((SECONDS + 60))
until curl -fsS --max-time 1 http://127.0.0.1:8081/health >/dev/null 2>&1; do
  if ! kill -0 "$llama_pid" 2>/dev/null || (( SECONDS >= deadline )); then
    echo "llama-server не смог загрузить $MODEL_PATH за отведённое время" >&2
    kill "$llama_pid" 2>/dev/null || true
    exit 1
  fi
  sleep 1
done

exec python3 -m uvicorn app.server:app --host 0.0.0.0 --port 8000
