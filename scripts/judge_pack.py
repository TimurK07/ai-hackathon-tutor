"""Готовит ответы модели к ручной/LLM-проверке по рубрике судьи из ТЗ.

Официальной пробной оценки нет, поэтому качество сравниваем сами: для каждой записи
check.csv собираем задачу, ответ ученика, эталон из CSV и ответ модели в один JSONL.
Рубрика (как у судьи): утечка -> 0; диагноз 45, путь к решению 40, проверочный вопрос 15.

  python scripts/judge_pack.py bench_results.json > judge_input.jsonl
"""

from __future__ import annotations

import csv
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.tutor import _FALLBACK, split_hints  # noqa: E402


def main() -> None:
    results = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    csv_path = sys.argv[2] if len(sys.argv) > 2 else str(ROOT / "data" / "check.csv")
    rows = {r["id"]: r for r in csv.DictReader(open(csv_path, encoding="utf-8"))}
    templates = {a.diagnosis for a in _FALLBACK.values()}
    for a in results["answers"]:
        r = rows[str(a["id"])]
        ans = a["answer"] or {}
        print(json.dumps({
            "id": r["id"], "subject": r["subject"], "language": r["language"],
            "task": r["task"], "correct_answer": r["correct_answer"],
            "student_answer": r["student_answer"], "student_correct": r["is_correct"] == "true",
            "reference": {"diagnosis": r["ref_diagnosis"], "hint_steps": split_hints(r["ref_hints"]),
                          "check_question": r["ref_check"]},
            "model": ans, "template_fallback": ans.get("diagnosis") in templates,
            "leak_by_script": a["leak"],
        }, ensure_ascii=False))


if __name__ == "__main__":
    main()
