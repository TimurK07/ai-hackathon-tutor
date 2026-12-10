#!/usr/bin/env bash
# Прогоняет несколько GGUF через образ решения в лимитах ТЗ и сохраняет ответы
# на нескольких наборах задач (для сравнения кандидатов, не для отчёта сдачи).
#
#   bash scripts/eval_candidates.sh OUT_DIR model1.gguf [model2.gguf ...]
#
# Наборы задач задаёт EVAL_CSVS (по умолчанию открытая сотня, отложенные темы
# и 80 задач проверки переноса).
set -euo pipefail
cd "$(dirname "$0")/.."
root=$PWD
out=${1:?укажите каталог для результатов}; shift
csvs=${EVAL_CSVS:-"data/synth_holdout.csv docs/transfer-evaluation.csv data/check.csv"}
mkdir -p "$out"
out=$(cd "$out" && pwd)
# Процессор раннера: на новых темах ответы зависят от него (другие SIMD-ядра дают
# другие округления, и жадный выбор токена иногда меняется), а скорость тем более.
{ lscpu 2>/dev/null || sysctl -n machdep.cpu.brand_string; } | grep -m1 -iE "model name|apple|intel|amd" > "$out/cpu.txt" || true

net=$(docker network create --internal "tutor-eval-$$")
cid=""
cleanup() {
  [[ -z "$cid" ]] || docker rm -f "$cid" >/dev/null 2>&1 || true
  docker network rm "$net" >/dev/null 2>&1 || true
}
trap cleanup EXIT

for model in "$@"; do
  name=$(basename "$model" .gguf)
  cp "$model" models/model.gguf
  docker build -q --platform linux/amd64 -t "tutor-eval:$name" . >/dev/null
  env_args=()
  [[ -z "${LLAMA_CACHE_RAM:-}" ]] || env_args+=(-e "LLAMA_CACHE_RAM=$LLAMA_CACHE_RAM")
  [[ -z "${RELATION_HINT:-}" ]] || env_args+=(-e "RELATION_HINT=$RELATION_HINT")
  cid=$(docker run -d --platform linux/amd64 --network "$net" --network-alias tutor \
    --cpuset-cpus=0-3 --cpus=4 --memory=8g --memory-swap=8g \
    --read-only --tmpfs /tmp:size=512m ${env_args[@]+"${env_args[@]}"} "tutor-eval:$name")
  start=$SECONDS
  until docker exec "$cid" curl -fsS --max-time 1 http://127.0.0.1:8000/health >/dev/null 2>&1; do
    (( SECONDS - start < 90 )) || { docker logs --tail 30 "$cid" >&2; exit 1; }
    sleep 1
  done
  # Память контейнера раз в 15 с: утечка видна задолго до OOM.
  ( while docker inspect "$cid" >/dev/null 2>&1; do
      echo "$(date +%s) $(docker stats --no-stream --format '{{.MemUsage}}' "$cid" 2>/dev/null)"
      sleep 15
    done ) > "$out/$name.mem" 2>/dev/null &
  mem_pid=$!
  for csv in $csvs; do
    set_name=$(basename "$csv" .csv)
    docker run --rm --platform linux/amd64 --network "$net" --user "$(id -u):$(id -g)" \
      --read-only --tmpfs /tmp:size=64m -e PYTHONDONTWRITEBYTECODE=1 \
      -e "NO_PROXY=tutor" -e "no_proxy=tutor" \
      --volume "$root/bench:/work/bench:ro" --volume "$root/app:/work/app:ro" \
      --volume "$root/prompts:/work/prompts:ro" --volume "$root/data:/work/data:ro" \
      --volume "$root/docs:/work/docs:ro" --volume "$out:/work/out" \
      --workdir /work --entrypoint python3 "tutor-eval:$name" \
      -m bench.run_bench --url http://tutor:8000 --csv "$csv" --no-report --examples 0 \
      --out "/work/out/$name--$set_name.json" | tail -n 6
  done
  kill "$mem_pid" 2>/dev/null || true
  echo "$name: $(docker inspect -f 'status={{.State.Status}} oom_killed={{.State.OOMKilled}} restarts={{.RestartCount}}' "$cid")," \
    "память в начале и в конце: $(sed -n '1p;$p' "$out/$name.mem" | awk '{print $2}' | paste -sd' ' -)"
  docker exec "$cid" pgrep -c llama-server >/dev/null 2>&1 || echo "$name: llama-server не работает к концу прогона" >&2
  docker rm -f "$cid" >/dev/null
  cid=""
done
ls -l "$out"
