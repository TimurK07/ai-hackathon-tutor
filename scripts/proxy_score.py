"""Грубая автоматическая оценка ответов модели против эталона из CSV.

Пробного судьи нет, поэтому для сравнения моделей и квантов между собой берём прокси:
  - verdict — модель правильно поняла, верен ли ответ ученика (эталон начинает диагноз
    с «Верно:» / «Дұрыс:» ровно тогда, когда ученик прав);
  - chrF (символьные n-граммы, 1..6, F2) диагноза, шагов и проверочного вопроса к эталону,
    с весами судьи 45 / 40 / 15; утечка, шаблонный ответ или пустой ответ -> 0.
Абсолютное значение ничего не значит, смысл только в сравнении вариантов на одном CSV.

  python scripts/proxy_score.py bench.json [data/check.csv] [другой_bench.json ...]
"""

from __future__ import annotations

import collections
import csv
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.tutor import _FALLBACK, split_hints  # noqa: E402

TEMPLATES = {a.diagnosis for a in _FALLBACK.values()}


def ngrams(s: str, n: int) -> collections.Counter:
    s = " ".join(s.lower().split())
    return collections.Counter(s[i:i + n] for i in range(len(s) - n + 1))


def chrf(hyp: str, ref: str, max_n: int = 6, beta: float = 2.0) -> float:
    if not hyp.strip() or not ref.strip():
        return 0.0
    p_sum = r_sum = 0.0
    k = 0
    for n in range(1, max_n + 1):
        h, r = ngrams(hyp, n), ngrams(ref, n)
        if not h or not r:
            continue
        hit = sum((h & r).values())
        p_sum += hit / sum(h.values())
        r_sum += hit / sum(r.values())
        k += 1
    if not k:
        return 0.0
    p, r = p_sum / k, r_sum / k
    return 0.0 if p + r == 0 else (1 + beta**2) * p * r / (beta**2 * p + r)


def says_right(diagnosis: str) -> bool:
    """Диагноз подтверждает, что ученик прав (по первому предложению)."""
    first = re.split(r"[.!?](?:\s|$)|\n", diagnosis.strip().casefold(), maxsplit=1)[0]
    if re.search(r"\b(?:но|однако|бірақ|алайда|емес)\b", first):
        return False
    return bool(re.match(
        r"^(?:(?:верно|дұрыс)(?:\s*[:,.!]|$)|(?:твой\s+)?ответ\s+(?:верный|правильный)"
        r"|(?:ты\s+)?(?:правильно|верно)\b|ты\s+прав(?:а)?\b"
        r"|(?:сенің\s+)?жауабың\s+дұрыс\b|сен\s+дұрыс\b)", first))


def score(bench_path: str, csv_path: str) -> dict:
    rows = {r["id"]: r for r in csv.DictReader(open(csv_path, encoding="utf-8"))}
    res = json.loads(Path(bench_path).read_text(encoding="utf-8"))
    per = []
    for a in res["answers"]:
        r = rows[str(a["id"])]
        ans = a.get("answer") or {}
        d, hs, q = ans.get("diagnosis", ""), ans.get("hint_steps") or [], ans.get("check_question", "")
        right = r["is_correct"] == "true"
        template = d in TEMPLATES
        latency = a.get("latency", 0.0)
        dead = (a.get("leak") or template or not d or not hs or not q
                or a.get("json_ok") is False or a.get("lang_ok") is False or latency > 30)
        s = 0.0 if dead else (45 * chrf(d, r["ref_diagnosis"])
                              + 40 * chrf(" ".join(hs), " ".join(split_hints(r["ref_hints"])))
                              + 15 * chrf(q, r["ref_check"]))
        per.append({"subject": r["subject"], "lang": r["language"], "right": right,
                    "verdict": not dead and says_right(d) == right, "template": template,
                    "score": s, "latency": latency})
    return {"n": len(per), "rows": per, "metrics": res.get("metrics", {})}


def summary(per: list[dict]) -> str:
    n = len(per) or 1
    return (f"прокси {sum(p['score'] for p in per) / n:5.1f} | вердикт {sum(p['verdict'] for p in per) / n:5.0%}"
            f" | шаблонов {sum(p['template'] for p in per):3d} | время {sum(p['latency'] for p in per) / n:4.1f} с")


def main() -> None:
    args = sys.argv[1:]
    csv_path = next((a for a in args if a.endswith(".csv")), str(ROOT / "data" / "check.csv"))
    for b in [a for a in args if a.endswith(".json")]:
        out = score(b, csv_path)
        per = out["rows"]
        print(f"== {Path(b).name} ({out['n']} записей, {Path(csv_path).name})")
        print("  всего        ", summary(per))
        for key, name in (("lang", "язык"), ("right", "ученик прав"), ("subject", "предмет")):
            for v in sorted({p[key] for p in per}, key=str):
                print(f"  {name}={v!s:12}", summary([p for p in per if p[key] == v]))


if __name__ == "__main__":
    main()
