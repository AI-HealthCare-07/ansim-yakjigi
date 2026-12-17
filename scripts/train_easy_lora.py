"""쉬운 약 설명 LoRA 학습(12/16 밤 → 12/19 평가). Mac(MPS)에서 돌린다.

정답은 식약처 e약은요(사람이 쓴 공식 설명)만 쓴다. AI가 쓴 글·이용자 서류는 쓰지 않는다.
데이터: data/processed/easy_pairs/{train,dev}.jsonl (scripts/build_easy_pairs.py). test.jsonl은 12/19 평가 전까지 보지 않는다.

준비(한 번만, 저장소 의존성과 따로):
  uv venv ~/easy_train --python 3.12
  uv pip install -p ~/easy_train torch transformers peft accelerate
실행(자는 동안 잠들지 않게 caffeinate):
  caffeinate -i ~/easy_train/bin/python scripts/train_easy_lora.py
이어서(중단 후): 같은 명령. 가장 최근 저장분부터 이어 간다.
"""
from __future__ import annotations

import argparse
import json
import math
import random
import time
from pathlib import Path

import torch
from peft import LoraConfig, PeftModel, get_peft_model
from transformers import AutoModelForCausalLM, AutoTokenizer

SYSTEM = ("너는 식약처 의약품 허가 원문을 일반인이 이해하기 쉬운 말로 옮기는 도우미다. "
          "원문에 없는 효능·권고·숫자를 더하지 않는다. 숫자·용량·횟수는 원문 그대로 쓴다.")
TASK = {"EE": "이 약을 어디에 쓰는지", "UD": "이 약을 어떻게 먹는지", "NB": "이 약을 먹을 때 주의할 점"}


def prompt_msgs(p: dict) -> list[dict]:
    return [{"role": "system", "content": SYSTEM},
            {"role": "user", "content": f"[{TASK[p['task']]}] 아래 허가 원문을 쉬운 말로 옮겨 주세요.\n\n{p['source']}"}]


def encode(tok, p: dict, max_len: int) -> tuple[list[int], list[int]] | None:
    head = tok.apply_chat_template(prompt_msgs(p), tokenize=False, add_generation_prompt=True)
    a = tok(head, add_special_tokens=False)["input_ids"]
    b = tok(p["target"] + tok.eos_token, add_special_tokens=False)["input_ids"]
    if len(a) + len(b) > max_len:
        a = a[: max(0, max_len - len(b))]
        if len(a) < 32:
            return None
    return a + b, [-100] * len(a) + b


def load(path: Path) -> list[dict]:
    return [json.loads(x) for x in path.open(encoding="utf-8")]


@torch.no_grad()
def dev_loss(model, data, dev) -> float:
    model.eval()
    tot = n = 0.0
    for ids, lab in data:
        x = torch.tensor([ids], device=dev)
        y = torch.tensor([lab], device=dev)
        tot += model(input_ids=x, labels=y).loss.item()
        n += 1
    model.train()
    return tot / max(n, 1)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="Qwen/Qwen2.5-1.5B-Instruct")  # Apache-2.0
    ap.add_argument("--data", default="data/processed/easy_pairs")
    ap.add_argument("--out", default="models/easy_lora")
    ap.add_argument("--epochs", type=float, default=2.0)
    ap.add_argument("--lr", type=float, default=2e-4)
    ap.add_argument("--accum", type=int, default=8)
    ap.add_argument("--max-len", type=int, default=1024)
    ap.add_argument("--save-every", type=int, default=200, help="최적화 단계 기준")
    ap.add_argument("--dev-n", type=int, default=150)
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--dtype", default="bf16", choices=["bf16", "fp16", "fp32"],
                    help="MPS에서 bf16 오류(NSException)가 나면 fp32")
    a = ap.parse_args()

    dev = "mps" if torch.backends.mps.is_available() else "cuda" if torch.cuda.is_available() else "cpu"
    dtype = {"bf16": torch.bfloat16, "fp16": torch.float16, "fp32": torch.float32}[a.dtype] if dev != "cpu" else torch.float32
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    log = (out / "train_log.txt").open("a", encoding="utf-8")

    def say(msg: str) -> None:
        line = f"{time.strftime('%m-%d %H:%M:%S')} {msg}"
        print(line, flush=True)
        log.write(line + "\n")
        log.flush()

    tok = AutoTokenizer.from_pretrained(a.model)
    train = [e for p in load(Path(a.data) / "train.jsonl") if (e := encode(tok, p, a.max_len))]
    random.Random(0).shuffle(train)
    devset = [e for p in load(Path(a.data) / "dev.jsonl")[: a.dev_n] if (e := encode(tok, p, a.max_len))]
    total = math.ceil(len(train) * a.epochs / a.accum)
    say(f"장치 {dev} {dtype} · 학습 {len(train)}개 · 점검 {len(devset)}개 · 최적화 {total}단계 · 평균 토큰 "
        f"{sum(len(i) for i, _ in train) / len(train):.0f}")
    if a.dry_run:
        return

    model = AutoModelForCausalLM.from_pretrained(a.model, torch_dtype=dtype).to(dev)
    model.gradient_checkpointing_enable()
    model.enable_input_require_grads()
    ckpts = sorted(out.glob("step_*"), key=lambda p: int(p.name.split("_")[1]))
    start = 0
    if ckpts:
        model = PeftModel.from_pretrained(model, ckpts[-1], is_trainable=True)
        start = int(ckpts[-1].name.split("_")[1])
        say(f"이어서 학습: {ckpts[-1].name}")
    else:
        cfg = LoraConfig(r=16, lora_alpha=32, lora_dropout=0.05, task_type="CAUSAL_LM",
                         target_modules=["q_proj", "k_proj", "v_proj", "o_proj", "gate_proj", "up_proj", "down_proj"])
        model = get_peft_model(model, cfg)
    model.train()
    params = [p for p in model.parameters() if p.requires_grad]
    opt = torch.optim.AdamW(params, lr=a.lr, weight_decay=0.0)
    sched = torch.optim.lr_scheduler.LambdaLR(
        opt, lambda s: min(1.0, (s + 1) / 30) * max(0.05, 1 - s / max(total, 1)))
    for _ in range(start):
        sched.step()

    say(f"시작 점검 손실 {dev_loss(model, devset, dev):.4f}" if start == 0 else "점검 손실은 다음 저장 때")
    step, micro, run, t0 = start, start * a.accum, 0.0, time.time()
    order = [train[i % len(train)] for i in range(int(len(train) * a.epochs))]
    for ids, lab in order[micro:]:
        x = torch.tensor([ids], device=dev)
        y = torch.tensor([lab], device=dev)
        loss = model(input_ids=x, labels=y).loss / a.accum
        loss.backward()
        run += loss.item()
        micro += 1
        if micro % a.accum:
            continue
        torch.nn.utils.clip_grad_norm_(params, 1.0)
        opt.step()
        sched.step()
        opt.zero_grad(set_to_none=True)
        step += 1
        if step % 20 == 0:
            el = time.time() - t0
            left = el / (step - start) * (total - step) / 3600
            say(f"{step}/{total} 학습 손실 {run / 20:.4f} · 남은 시간 약 {left:.1f}시간")
            run = 0.0
        if step % a.save_every == 0 or step == total:
            model.save_pretrained(out / f"step_{step}")
            say(f"저장 step_{step} · 점검 손실 {dev_loss(model, devset, dev):.4f}")
    model.save_pretrained(out / "final")
    tok.save_pretrained(out / "final")
    say("끝")


if __name__ == "__main__":
    main()
