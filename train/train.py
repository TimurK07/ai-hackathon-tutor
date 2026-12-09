"""Дообучение Qwen3.5-0.8B на эталонных ответах репетитора.

LoRA (по умолчанию) или полное дообучение -> слияние весов -> HF-папка, которую
train/build_gguf.sh превращает в model.gguf для llama.cpp.

Обучающий пример строится той же функцией app.tutor.build_messages, что и запрос
в сервисе, поэтому модель учится ровно на том промпте, который увидит в Docker-образе.
Лосс считается только по ответу ассистента (JSON), промпт замаскирован.

Запуск в Kaggle (GPU T4):  python train/train.py --out /kaggle/working/merged
Быстрая проверка локально: python train/train.py --limit 16 --max-steps 2 --out /tmp/merged

Kaggle даёт две T4. Учим на одной: при двух картах transformers включает nn.DataParallel,
и Triton-ядра FLA для слоёв Gated DeltaNet падают при автотюнинге из двух потоков.
Ядра FLA (kernels-community/fla) ускоряют эти слои в разы, но на T4 могут не завестись:
перед обучением 2 пробных шага в отдельном процессе решают, включать ли их (--hub-kernels auto).

Память T4 (15 ГБ) съедают в основном логиты: словарь Qwen3.5 — 248 тыс. токенов, и при батче 8
одна их копия занимает ~3.5 ГБ. Поэтому батч 2 и накопление градиента 8 (эффективный батч 16).
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import random
import subprocess
import sys
import time
from pathlib import Path

# до первого обращения к CUDA: одна карта, без DataParallel
os.environ.setdefault("CUDA_VISIBLE_DEVICES", "0")
os.environ.setdefault("PYTORCH_CUDA_ALLOC_CONF", "expandable_segments:True")

import torch  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.tutor import DEFAULT_MODEL_ID, build_messages, reference_json  # noqa: E402


def load_rows(paths: list[str]) -> list[dict]:
    rows = []
    for p in paths:
        with open(p, encoding="utf-8") as f:
            rows += [r for r in csv.DictReader(f) if r.get("ref_diagnosis")]
    return rows


class Encoder:
    """prompt (маска -100) + JSON-ответ + конец реплики."""

    def __init__(self, tok, max_len: int):
        self.tok, self.max_len = tok, max_len
        # как шаблон закрывает реплику ассистента (<|im_end|>\n у ChatML)
        probe = [{"role": "user", "content": "x"}, {"role": "assistant", "content": "MARK"}]
        rendered = tok.apply_chat_template(probe, tokenize=False, enable_thinking=False)
        self.turn_end = rendered[rendered.rindex("MARK") + len("MARK"):]
        if not self.turn_end.strip():
            raise RuntimeError(f"не нашёл конец реплики в шаблоне: {rendered!r}")

    def prompt_text(self, row: dict) -> str:
        return self.tok.apply_chat_template(build_messages(row, []), tokenize=False,
                                            add_generation_prompt=True, enable_thinking=False)

    def __call__(self, row: dict) -> dict:
        p_ids = self.tok(self.prompt_text(row), add_special_tokens=False)["input_ids"]
        c_ids = self.tok(reference_json(row) + self.turn_end, add_special_tokens=False)["input_ids"]
        ids = (p_ids + c_ids)[: self.max_len]
        labels = ([-100] * len(p_ids) + c_ids)[: self.max_len]
        return {"input_ids": ids, "labels": labels}


def collate(pad_id: int):
    def fn(batch):
        n = max(len(b["input_ids"]) for b in batch)
        ids = torch.full((len(batch), n), pad_id, dtype=torch.long)
        labels = torch.full((len(batch), n), -100, dtype=torch.long)
        mask = torch.zeros((len(batch), n), dtype=torch.long)
        for i, b in enumerate(batch):
            k = len(b["input_ids"])
            ids[i, :k] = torch.tensor(b["input_ids"])
            labels[i, :k] = torch.tensor(b["labels"])
            mask[i, :k] = 1
        return {"input_ids": ids, "labels": labels, "attention_mask": mask}
    return fn


def load_model(model_id: str, dtype):
    from transformers import AutoModelForCausalLM
    return AutoModelForCausalLM.from_pretrained(model_id, dtype=dtype)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default=DEFAULT_MODEL_ID)
    ap.add_argument("--train", nargs="+", default=[str(ROOT / "data" / "train.csv")])
    ap.add_argument("--eval", default=str(ROOT / "data" / "check.csv"))
    ap.add_argument("--out", required=True, help="папка для слитой модели (HF-формат)")
    ap.add_argument("--full", action="store_true", help="полное дообучение вместо LoRA")
    ap.add_argument("--epochs", type=float, default=3)
    ap.add_argument("--lr", type=float, default=None)
    ap.add_argument("--rank", type=int, default=64)
    ap.add_argument("--batch", type=int, default=2)
    ap.add_argument("--accum", type=int, default=8)
    ap.add_argument("--max-len", type=int, default=768)
    ap.add_argument("--max-steps", type=int, default=-1)
    ap.add_argument("--limit", type=int, help="взять первые N записей (для проверки пайплайна)")
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--hub-kernels", choices=["auto", "on", "off"], default="auto",
                    help="ядра FLA из kernels-community для Gated DeltaNet (только CUDA)")
    ap.add_argument("--dry-run", action="store_true", help="только шаги обучения, без сохранения")
    ap.add_argument("--relation-hint", action="store_true",
                    help="строка о связи ответа ученика с верным в промпте (как RELATION_HINT=1 в сервисе)")
    args = ap.parse_args()
    if args.relation_hint:
        import app.relation
        app.relation.ENABLED = True

    if args.hub_kernels == "auto":
        args.hub_kernels = "off"
        if torch.cuda.is_available():
            print("== пробные шаги с ядрами FLA ==", flush=True)
            probe = subprocess.run([sys.executable, __file__, *sys.argv[1:], "--hub-kernels", "on",
                                    "--dry-run", "--limit", "16", "--max-steps", "2", "--eval", ""])
            args.hub_kernels = "on" if probe.returncode == 0 else "off"
        print(f"== ядра FLA: {args.hub_kernels} ==", flush=True)
    if args.hub_kernels == "off":
        # до импорта transformers/kernels: слои работают на PyTorch-реализации
        os.environ["USE_HUB_KERNELS"] = "NO"
        os.environ["DISABLE_KERNEL_MAPPING"] = "1"

    from transformers import AutoTokenizer, Trainer, TrainingArguments, set_seed

    set_seed(args.seed)
    cuda = torch.cuda.is_available()
    # T4 не умеет bf16 аппаратно (без флага torch считает эмуляцию поддержкой):
    # веса в fp32, вычисления в fp16 (autocast)
    bf16 = cuda and torch.cuda.is_bf16_supported(including_emulation=False)
    fp16 = cuda and not bf16
    print(f"== точность: {'bf16' if bf16 else 'fp16' if fp16 else 'fp32'}, "
          f"батч {args.batch} × накопление {args.accum} ==", flush=True)

    tok = AutoTokenizer.from_pretrained(args.model)
    pad_id = tok.pad_token_id if tok.pad_token_id is not None else tok.eos_token_id
    enc = Encoder(tok, args.max_len)

    train_rows = load_rows(args.train)
    eval_rows = load_rows([args.eval]) if args.eval else []
    random.Random(args.seed).shuffle(train_rows)
    if args.limit:
        train_rows, eval_rows = train_rows[: args.limit], eval_rows[: max(4, args.limit // 4)]
    train_ds = [enc(r) for r in train_rows]
    eval_ds = [enc(r) for r in eval_rows]
    lens = sorted(len(x["input_ids"]) for x in train_ds)
    cut = sum(1 for r in train_rows if len(enc(r)["input_ids"]) >= args.max_len)
    print(f"train {len(train_ds)}, eval {len(eval_ds)}; токенов: медиана {lens[len(lens) // 2]}, "
          f"макс {lens[-1]}, обрезано {cut}")
    print("=== пример ===\n" + tok.decode(train_ds[0]["input_ids"]))

    model = load_model(args.model, torch.float32)
    model.config.use_cache = False
    if args.full:
        lr = args.lr or 2e-5
    else:
        from peft import LoraConfig, get_peft_model
        lr = args.lr or 2e-4
        model = get_peft_model(model, LoraConfig(
            r=args.rank, lora_alpha=args.rank * 2, lora_dropout=0.05,
            target_modules="all-linear", task_type="CAUSAL_LM"))
        model.print_trainable_parameters()

    targs = TrainingArguments(
        output_dir=str(Path(args.out).parent / "checkpoints"),
        num_train_epochs=args.epochs, max_steps=args.max_steps,
        per_device_train_batch_size=args.batch, per_device_eval_batch_size=args.batch,
        gradient_accumulation_steps=args.accum,
        learning_rate=lr, lr_scheduler_type="cosine", warmup_steps=0.03, weight_decay=0.0,
        fp16=fp16, bf16=bf16,
        gradient_checkpointing=True, gradient_checkpointing_kwargs={"use_reentrant": False},
        logging_steps=10, eval_strategy="epoch" if eval_ds else "no", save_strategy="no",
        report_to="none", seed=args.seed, remove_unused_columns=False,
        train_sampling_strategy="group_by_length", dataloader_num_workers=2 if cuda else 0,
    )
    trainer = Trainer(model=model, args=targs, train_dataset=train_ds,
                      eval_dataset=eval_ds or None, data_collator=collate(pad_id))
    t0 = time.time()
    trainer.train()
    print(f"обучение заняло {(time.time() - t0) / 60:.1f} мин")
    if args.dry_run:
        return
    metrics = trainer.evaluate() if eval_ds else {}
    print("eval:", metrics)

    if not args.full:
        model = model.merge_and_unload()
    model.config.use_cache = True
    model = model.to(torch.bfloat16)
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    model.save_pretrained(out, safe_serialization=True)
    tok.save_pretrained(out)
    (out / "train_info.json").write_text(json.dumps({
        "base_model": args.model, "method": "full" if args.full else f"lora r={args.rank}",
        "epochs": args.epochs, "lr": lr, "train_rows": len(train_ds),
        "train_files": args.train, "hub_kernels": args.hub_kernels,
        "batch": args.batch, "accum": args.accum, "precision": "bf16" if bf16 else "fp16" if fp16 else "fp32",
        "relation_hint": args.relation_hint,
        "eval": metrics,
    }, ensure_ascii=False, indent=2), encoding="utf-8")
    print("сохранено в", out)


if __name__ == "__main__":
    main()
