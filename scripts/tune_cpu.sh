#!/usr/bin/env bash
# Пилот на восьми открытых задачах, один Linux x86-64 Docker-хост с четырьмя CPU.
set -euo pipefail
cd "$(dirname "$0")/.."
sha=6bbd83046844cc01dffc8ad88f6a49baf86f574224ccceec32355c6f2057cc03
printf '%s  models/model.gguf\n' "$sha" | sha256sum --check
mkdir -p runs/speed-tuning/results
out=$(mktemp -d "$PWD/runs/speed-tuning/results/run-XXXXXXXX")
net=""
cid=""
cleanup() {
  [[ -z "$cid" ]] || docker rm -f "$cid" >/dev/null 2>&1 || true
  [[ -z "$net" ]] || docker network rm "$net" >/dev/null 2>&1 || true
}
trap cleanup EXIT
platform=(--platform linux/amd64)
limits=(--cpuset-cpus=0-3 --cpus=4 --memory=8g --memory-swap=8g --read-only --tmpfs /tmp:size=512m)
docker build "${platform[@]}" --iidfile "$out/image-id" .
image=$(cat "$out/image-id")
net=$(docker network create --internal "tune-$(basename "$out")")
git rev-parse HEAD > "$out/commit"
lscpu > "$out/cpu.txt"
cat /sys/fs/cgroup/cpuset.cpus.effective >> "$out/cpu.txt" 2>/dev/null || true
docker run --rm "${platform[@]}" "${limits[@]}" --network none --entrypoint sha256sum "$image" \
  /srv/tutor/models/model.gguf > "$out/model.sha256"
[[ $(cut -d' ' -f1 "$out/model.sha256") == "$sha" ]]

python3 - "$out" <<'PY'
import csv
import json
import sys
from pathlib import Path

out = Path(sys.argv[1])
with open("data/check.csv", encoding="utf-8") as source:
    dataset = {r["id"]: r for r in csv.DictReader(source)}
fields = ("id", "subject", "language", "task", "correct_answer", "student_answer")
# Каждый блок содержит четыре предмета, два языка и два верных ответа ученика.
blocks = {"a": ["1","4","17","15"], "b": ["6","70","7","54"]}
for name, ids in blocks.items():
    records = [{f: dataset[i][f] for f in fields} for i in ["23", *ids]]
    (out / f"cases-{name}.json").write_text(json.dumps(records, ensure_ascii=False, indent=2))
assert len({(dataset[i]["subject"], dataset[i]["language"]) for ids in blocks.values() for i in ids}) == 8
PY

# Короткие отдельные тесты обработки промпта и декодирования без HTTP.
if docker run --rm "${platform[@]}" "${limits[@]}" --network none --entrypoint sh "$image" -ec '
  bin=$(command -v llama-bench || true)
  for path in /opt/llama/bin-dir/llama-bench /app/llama-bench /app/bin/llama-bench; do
    if [ -z "$bin" ] && [ -x "$path" ]; then bin=$path; fi
  done
  [ -n "$bin" ] || { echo "llama-bench отсутствует в образе" >&2; exit 77; }
  exec "$bin" -m /srv/tutor/models/model.gguf -t 2,3,4 -p 128 -n 48 -r 2 -ngl 0 -o json
' > "$out/llama-bench.json" 2> "$out/llama-bench.log"; then
  echo 0 > "$out/llama-bench.status"
  echo "llama-bench: завершён"
else
  code=$?
  echo "$code" > "$out/llama-bench.status"
  echo "llama-bench: код $code; подробности в llama-bench.log. Продолжаю проверку /tutor."
fi

# Каждый блок запускается с чистым слотом и отдельным одинаковым прогревом.
# Обратный порядок второго блока уравнивает среднюю позицию режимов в эксперименте.
for run in a:4 a:3 a:2 b:2 b:3 b:4; do
  block=${run%:*}
  threads=${run#*:}
  start=$SECONDS
  cid=$(docker run -d "${platform[@]}" "${limits[@]}" --network "$net" --network-alias tutor \
    -e "LLAMA_THREADS=$threads" "$image")
  until docker exec "$cid" curl -fsS --max-time 1 http://127.0.0.1:8000/health >/dev/null 2>&1; do
    if (( SECONDS-start >= 60 )) || [[ $(docker inspect -f '{{.State.Running}}' "$cid") != true ]]; then
      docker logs --tail 30 "$cid" >&2
      exit 1
    fi
    sleep 1
  done
  docker top "$cid" -eo pid,args > "$out/processes-$block-$threads.txt"
  echo "Блок $block, потоки $threads, готов за $((SECONDS-start)) с"
  docker run -i --rm "${platform[@]}" --network "$net" --read-only --tmpfs /tmp:size=64m \
    --entrypoint python3 "$image" -c '
import json, sys, time
import requests

records = []
for i, row in enumerate(json.load(sys.stdin)):
    result = {"id": row["id"], "warmup": i == 0}
    try:
        start = time.perf_counter()
        response = requests.post("http://tutor:8000/tutor", json=row, timeout=30,
                                 proxies={"http": "", "https": ""})
        result.update(latency=time.perf_counter()-start, status=response.status_code,
                      backend_error=response.headers.get("X-Tutor-Backend-Error") == "1")
        response.raise_for_status()
        result["answer"] = response.json()
    except (requests.RequestException, ValueError) as exc:
        result["error"] = str(exc)
    records.append(result)
print(json.dumps(records, ensure_ascii=False))
' < "$out/cases-$block.json" > "$out/http-$block-$threads.json"

  # Токенизация после всех измеренных запросов данного режима.
  docker exec -i "$cid" python3 -c '
import json, sys
import requests

rows = json.load(sys.stdin)
with requests.Session() as session:
    session.trust_env = False
    for row in rows:
        if row["warmup"] or "error" in row:
            continue
        try:
            a = row["answer"]
            text = " ".join([a["diagnosis"], *a["hint_steps"], a["check_question"]])
            response = session.post("http://127.0.0.1:8081/tokenize", timeout=3,
                                    json={"content": text, "add_special": False, "parse_special": False})
            response.raise_for_status()
            ids = response.json()["tokens"]
            if not isinstance(ids,list) or not ids or not all(type(t) is int for t in ids):
                raise ValueError("invalid token IDs")
            row["tokens"] = len(ids)
        except (requests.RequestException, KeyError, TypeError, ValueError) as exc:
            row["tokenizer_error"] = str(exc)
print(json.dumps(rows, ensure_ascii=False, indent=2))
' < "$out/http-$block-$threads.json" > "$out/answers-$block-$threads.json"
  docker rm -f "$cid" >/dev/null
  cid=""
done

python3 - "$out" <<'PY'
import csv
import json
import statistics
import sys
from pathlib import Path

from app.leak import is_same_answer, leaks_answer
from app.tutor import _FALLBACK
from bench.run_bench import looks_kazakh, valid_response

out = Path(sys.argv[1])
with open("data/check.csv", encoding="utf-8") as source:
    data = {r["id"]: r for r in csv.DictReader(source)}
fallback = [a.to_dict() for a in _FALLBACK.values()]
def valid(row):
    a = row.get("answer")
    if (row.get("status") != 200 or row.get("backend_error") or not valid_response(a)
            or a in fallback or not 0 < row["latency"] <= 30):
        return False
    ref = data[row["id"]]
    text = " ".join([a["diagnosis"], *a["hint_steps"], a["check_question"]])
    return (looks_kazakh(text) == (ref["language"] == "kk")
            and (is_same_answer(ref["student_answer"], ref["correct_answer"])
                 or not leaks_answer(text, ref["correct_answer"], ref["task"])))

rows = {}
warmups_ok = {}
plan = {}
for phase in ("a","b"):
    plan[phase] = [r["id"] for r in json.loads((out / f"cases-{phase}.json").read_text())]
for threads in (4,3,2):
    rows[threads] = {}
    warmups_ok[threads] = True
    for phase in ("a","b"):
        batch = json.loads((out / f"answers-{phase}-{threads}.json").read_text())
        assert [r["id"] for r in batch] == plan[phase] and [r["warmup"] for r in batch] == [True, False, False, False, False]
        warmups_ok[threads] &= valid(batch[0])
        for r in batch[1:]:
            r["valid"] = valid(r) and bool(r.get("tokens"))
            if r["valid"]:
                r["tokens_per_second"] = r["tokens"]/r["latency"]
            rows[threads][r["id"]] = r

def median(values):
    return statistics.median(values) if values else None

summary = {"run_order":["a:4","a:3","a:2","b:2","b:3","b:4"], "case_ids_including_warmup":plan,
           "reference_threads":4, "baseline_image_id":(out/"image-id").read_text().strip(),
           "llama_bench_exit_code":int((out/"llama-bench.status").read_text()),
           "commit":(out/"commit").read_text().strip(), "model_sha256":(out/"model.sha256").read_text().split()[0],
           "method":"Eight public cases, one per subject and language. Median of joined final answer tokens / HTTP seconds; no hidden judge filter.",
           "modes":{}}
for threads, cases in rows.items():
    pairs = []
    for key, r in cases.items():
        base = rows[4][key]
        exact = isinstance(r.get("answer"), dict) and r["answer"] == base.get("answer")
        pair = {"id":key, "valid":r["valid"], "same_answer_as_4":exact}
        if base["valid"] and r["valid"]:
            pair.update(tokens=r["tokens"], latency_s=r["latency"], tokens_per_second=r["tokens_per_second"],
                        delta_tokens_per_second=r["tokens_per_second"]-base["tokens_per_second"],
                        speed_ratio=r["tokens_per_second"]/base["tokens_per_second"])
        pairs.append(pair)
    good = [p for p in pairs if p["valid"]]
    paired = [p for p in pairs if "speed_ratio" in p]
    exact = sum(p["same_answer_as_4"] for p in pairs)
    summary["modes"][str(threads)] = {
        "sample_size":len(pairs), "valid":len(good), "same_answers_as_4":exact, "warmups_ok":warmups_ok[threads],
        "paired_valid":len(paired),
        "median_http_latency_s":median([r["latency"] for r in cases.values() if r["valid"]]),
        "median_final_tokens_per_http_second":median([r["tokens_per_second"] for r in cases.values() if r["valid"]]),
        "median_paired_delta_tokens_per_second":median([p["delta_tokens_per_second"] for p in paired]),
        "median_paired_speed_ratio":median([p["speed_ratio"] for p in paired]),
        "faster_rows_than_4":sum(p["speed_ratio"]>1 for p in paired),
        "comparable_with_equal_outputs":warmups_ok[4] and warmups_ok[threads] and len(paired)==exact==8,
        "pairs":pairs}
(out/"summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2)+"\n")
for threads,v in summary["modes"].items():
    print(f"threads={threads}",json.dumps({k:n for k,n in v.items() if k!="pairs"}, ensure_ascii=False))
print("Подтверждайте выигрыш полным 100-строчным бенчем до изменения настройки сервиса.")
if not summary["modes"]["4"]["comparable_with_equal_outputs"]:
    raise SystemExit("Контрольный режим 4 потоков не прошёл обязательные проверки")
PY
echo "Результаты: $out"
