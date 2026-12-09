"""Готовит копию ноутбука kaggle/ под другой вариант обучения (свой slug и TRAIN_ARGS).

  python kaggle/variant.py OUT_DIR SLUG_SUFFIX "TRAIN_ARGS"
  kaggle kernels push -p OUT_DIR

Пример: python kaggle/variant.py /tmp/k-synth synth "--train data/train.csv data/synth_train.csv"
"""

import json
import shutil
import sys
from pathlib import Path

out, suffix, train_args = Path(sys.argv[1]), sys.argv[2], sys.argv[3]
src = Path(__file__).resolve().parent
out.mkdir(parents=True, exist_ok=True)

meta = json.loads((src / "kernel-metadata.json").read_text(encoding="utf-8"))
meta["id"] = f"{meta['id']}-{suffix}"
meta["title"] = f"{meta['title']}-{suffix}"
(out / "kernel-metadata.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")

nb = json.loads((src / meta["code_file"]).read_text(encoding="utf-8"))
hits = 0
for cell in nb["cells"]:
    for i, line in enumerate(cell["source"]):
        if line.startswith("TRAIN_ARGS = "):
            cell["source"][i] = f"TRAIN_ARGS = {json.dumps(train_args)}\n"
            hits += 1
assert hits == 1, f"строка TRAIN_ARGS найдена {hits} раз"
(out / meta["code_file"]).write_text(json.dumps(nb, ensure_ascii=False, indent=1), encoding="utf-8")
print(meta["id"], "->", out)
