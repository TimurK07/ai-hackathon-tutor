"""Create a separate Kaggle experiment while keeping the released notebook reproducible.

python kaggle/variant.py /tmp/k-synth synth "--train data/train.csv data/synth_train.csv"
"""

import argparse
import json
import re
from pathlib import Path


def replace_setting(notebook, name, value):
    updates = 0
    for cell in notebook["cells"]:
        for index, line in enumerate(cell["source"]):
            if line.startswith(f"{name} = "):
                cell["source"][index] = f"{name} = {json.dumps(value)}\n"
                updates += 1
    if updates != 1:
        raise ValueError(f"Expected one setting named {name}, found {updates}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path)
    parser.add_argument("suffix")
    parser.add_argument("train_args")
    parser.add_argument("--revision", help="full Git commit containing the training code and data")
    parser.add_argument("--quant", action="append",
                        help="Q8_0, Q6_K, Q5_K_M or Q4_K_M, optionally with -E4/-E5/-E6/-E8 embedding type")
    args = parser.parse_args()
    if args.revision and not re.fullmatch(r"[a-f0-9]{40}", args.revision):
        parser.error("--revision must be a full Git commit")
    for quant in args.quant or []:
        if not re.fullmatch(r"(Q8_0|Q6_K|Q5_K_M|Q4_K_M)(-E[4568])?", quant):
            parser.error(f"unsupported quant {quant}")
    src = Path(__file__).resolve().parent
    if args.out.resolve() == src:
        parser.error("use a separate output directory")
    meta = json.loads((src / "kernel-metadata.json").read_text(encoding="utf-8"))
    notebook = json.loads((src / meta["code_file"]).read_text(encoding="utf-8"))
    meta["id"] += "-" + args.suffix
    meta["title"] += "-" + args.suffix
    replace_setting(notebook, "TRAIN_ARGS", args.train_args)
    if args.revision:
        replace_setting(notebook, "TRAIN_REVISION", args.revision)
    if args.quant:
        replace_setting(notebook, "quants", list(dict.fromkeys(args.quant)))
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / "kernel-metadata.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    (args.out / meta["code_file"]).write_text(json.dumps(notebook, ensure_ascii=False, indent=1), encoding="utf-8")
    print(meta["id"], "->", args.out)


if __name__ == "__main__":
    main()
