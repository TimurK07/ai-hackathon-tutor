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
  cid=$(docker run -d --platform linux/amd64 --network "$net" --network-alias tutor \
    --cpuset-cpus=0-3 --cpus=4 --memory=8g --memory-swap=8g \
    --read-only --tmpfs /tmp:size=512m "tutor-eval:$name")
  start=$SECONDS
  until docker exec "$cid" curl -fsS --max-time 1 http://127.0.0.1:8000/health >/dev/null 2>&1; do
    (( SECONDS - start < 90 )) || { docker logs --tail 30 "$cid" >&2; exit 1; }
    sleep 1
  done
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
  docker rm -f "$cid" >/dev/null
  cid=""
done
ls -l "$out"
