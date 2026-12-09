#!/usr/bin/env bash
# Без аргументов проверяет GGUF команды и сохраняет отчёт полного прогона.
# --smoke проверяет HTTP-контракт на четырёх задачах. При отсутствии GGUF берётся база.
set -euo pipefail
cd "$(dirname "$0")/.."
root=$PWD
mode=${1:-full}
case "$mode" in
  full) [[ -s models/model.gguf ]] || { echo "Нужен файл models/model.gguf" >&2; exit 1; } ;;
  --smoke) ;;
  *) echo "Использование: bash scripts/verify_docker.sh [--smoke]" >&2; exit 2 ;;
esac

image=${IMAGE:-ai-tutor:dev}
stage=$(mktemp -d "${TMPDIR:-/tmp}/tutor-bench.XXXXXX")
net=""
cid=""
cleanup() {
  [[ -z "$cid" ]] || docker rm -f "$cid" >/dev/null 2>&1 || true
  [[ -z "$net" ]] || docker network rm "$net" >/dev/null 2>&1 || true
  rm -rf "$stage"
}
trap cleanup EXIT
docker build --platform linux/amd64 --iidfile "$stage/image-id" -t "$image" .
image=$(cat "$stage/image-id")
image_bytes=$(docker image inspect "$image" --format '{{.Size}}')
(( image_bytes <= 10000000000 )) || { echo "Образ занимает $image_bytes байт" >&2; exit 1; }

net=$(docker network create --internal "tutor-$(basename "$stage")")
start=$SECONDS
cid=$(docker run -d --platform linux/amd64 --network "$net" --network-alias tutor \
  --cpuset-cpus=0-3 --cpus=4 --memory=8g --memory-swap=8g \
  --read-only --tmpfs /tmp:size=512m "$image")
until docker exec "$cid" curl -fsS --max-time 1 http://127.0.0.1:8000/health >/dev/null 2>&1; do
  if (( SECONDS - start >= 60 )) || [[ $(docker inspect -f '{{.State.Running}}' "$cid") != true ]]; then
    docker logs --tail 30 "$cid" >&2
    exit 1
  fi
  sleep 1
done
ready_s=$((SECONDS - start))
(( ready_s <= 60 )) || { echo "HTTP запустился за $ready_s с при лимите 60 с" >&2; exit 1; }
echo "HTTP готов за $ready_s с, размер образа $image_bytes байт"

args=(--url http://tutor:8000 --csv data/check.csv --strict-backend --examples 0 --out results.json)
if [[ "$mode" = --smoke ]]; then
  args+=(--limit 4 --no-report)
else
  local_hash=$(python3 -c 'from bench.report import MODEL, _sha256; print(_sha256(MODEL))')
  image_hash=$(docker exec "$cid" sha256sum /srv/tutor/models/model.gguf)
  [[ ${image_hash%% *} == "$local_hash" ]] || { echo "Веса в образе отличаются от models/model.gguf" >&2; exit 1; }
  echo "SHA-256 модели $local_hash"
fi

revision=$(git rev-parse HEAD)
if [[ -n $(git status --porcelain -- app docker bench data prompts scripts Dockerfile Makefile requirements.txt .dockerignore) ]]; then
  revision+=" (изменения в рабочем дереве)"
fi
origin=$(git config --get remote.origin.url || true)
# В базовом образе нет git. Передаём сведения о ревизии из каталога сборки.
docker run --rm --platform linux/amd64 --network "$net" --user "$(id -u):$(id -g)" \
  --read-only --tmpfs /tmp:size=64m -e PYTHONDONTWRITEBYTECODE=1 \
  -e "BENCH_COMMIT=$revision" -e "BENCH_REPOSITORY=$origin" \
  -e "BENCH_SERVICE_LIMITS=linux/amd64, 4 CPU, 8 ГиБ, изолированная сеть, read-only, /tmp 512 МиБ" \
  -e "NO_PROXY=tutor,127.0.0.1,localhost" -e "no_proxy=tutor,127.0.0.1,localhost" \
  --volume "$stage:/work" --volume "$root/bench:/work/bench:ro" \
  --volume "$root/app:/work/app:ro" --volume "$root/prompts:/work/prompts:ro" \
  --volume "$root/data:/work/data:ro" --volume "$root/models:/work/models:ro" \
  --workdir /work --entrypoint python3 "$image" -m bench.run_bench "${args[@]}"

python3 - "$stage/results.json" "$mode" <<'PY'
import csv
import json
import sys
from pathlib import Path

from app.tutor import _FALLBACK

path, mode = sys.argv[1:]
answers = json.loads(Path(path).read_text(encoding="utf-8"))["answers"]
with open("data/check.csv", encoding="utf-8") as source:
    ids = [row["id"] for row in csv.DictReader(source)]
expected = ids[:4] if mode == "--smoke" else ids
if [str(row["id"]) for row in answers] != expected:
    raise SystemExit("Набор проверенных задач отличается от ожидаемого")
for row in answers:
    answer = row["answer"] or {}
    steps = answer.get("hint_steps")
    if (set(answer) != {"diagnosis", "hint_steps", "check_question"}
            or not isinstance(steps, list) or not 2 <= len(steps) <= 4
            or not all(isinstance(s, str) and s.strip() for s in [answer["diagnosis"], *steps, answer["check_question"]])
            or not row["json_ok"] or not row["lang_ok"] or row["leak"]):
        raise SystemExit(f"Нарушение контракта в задаче {row['id']}")
generic = [value.to_dict() for value in _FALLBACK.values()]
if all(row["answer"] in generic for row in answers):
    raise SystemExit("Все ответы совпали с резервными шаблонами")
if mode != "--smoke":
    times = [row["latency"] for row in answers]
    if sum(times) / len(times) > 10 or max(times) > 30:
        raise SystemExit("Превышен лимит времени из ТЗ")
print(f"HTTP-проверку прошли {len(answers)} записей")
PY
if [[ "$mode" = full ]]; then
  mkdir -p reports
  cp "$stage"/reports/*.md reports/
  cp "$stage/results.json" bench_results.json
  cp "$stage/BENCH_REPORT.md" BENCH_REPORT.md
fi
