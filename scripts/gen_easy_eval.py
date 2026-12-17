"""학습한 쉬운 설명 모델로 평가용 문장 만들기(12/17). Mac(MPS)에서 실행.
- test.jsonl: 과제마다 앞 N개(정답=e약은요 있음). 학습·점검에 안 쓴 성분 묶음이다.
- etc_probe.jsonl: 전문의약품 40개(정답 없음, 규칙 검사용)
출력: <adapter 상위>/eval/gen_{test,etc}.jsonl. 채점은 scripts/score_easy_eval.py
  caffeinate -i ~/easy_train/bin/python scripts/gen_easy_eval.py
"""
import argparse
import json
import sys
import time
from pathlib import Path

import torch
from peft import PeftModel
from transformers import AutoModelForCausalLM, AutoTokenizer

sys.path.insert(0, str(Path(__file__).parent))
from train_easy_lora import prompt_msgs  # noqa: E402


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="Qwen/Qwen2.5-0.5B-Instruct")
    ap.add_argument("--adapter", default="models/easy_lora_05b/final")
    ap.add_argument("--per-task", type=int, default=40, help="test에서 과제마다 몇 개")
    ap.add_argument("--max-new", type=int, default=320)
    ap.add_argument("--base-only", action="store_true", help="학습 전 모델로 비교용")
    a = ap.parse_args()
    dev = "mps" if torch.backends.mps.is_available() else "cpu"
    tok = AutoTokenizer.from_pretrained(a.model)
    model = AutoModelForCausalLM.from_pretrained(a.model, torch_dtype=torch.float32).to(dev)
    if not a.base_only:
        model = PeftModel.from_pretrained(model, a.adapter).to(dev)
    model.eval()
    outdir = Path(a.adapter).parent / ("eval_base" if a.base_only else "eval")
    outdir.mkdir(parents=True, exist_ok=True)
    data = Path("data/processed/easy_pairs")
    test = [json.loads(x) for x in (data / "test.jsonl").open(encoding="utf-8")]
    sets = {"test": [p for t in ("EE", "UD", "NB") for p in [q for q in test if q["task"] == t][: a.per_task]],
            "etc": [json.loads(x) for x in (data / "etc_probe.jsonl").open(encoding="utf-8")]}
    for name, rows in sets.items():
        path = outdir / f"gen_{name}.jsonl"
        done = sum(1 for _ in path.open(encoding="utf-8")) if path.exists() else 0
        t0 = time.time()
        with path.open("a", encoding="utf-8") as w:
            for i, p in enumerate(rows[done:], start=done + 1):
                ids = tok.apply_chat_template(prompt_msgs(p), add_generation_prompt=True, return_tensors="pt").to(dev)
                with torch.no_grad():
                    out = model.generate(ids, max_new_tokens=a.max_new, do_sample=False, repetition_penalty=1.1,
                                         pad_token_id=tok.eos_token_id)
                gen = tok.decode(out[0, ids.shape[1]:], skip_special_tokens=True).strip()
                w.write(json.dumps({**p, "output": gen}, ensure_ascii=False) + "\n")
                w.flush()
                if i % 10 == 0:
                    el = (time.time() - t0) / (i - done)
                    print(f"{name} {i}/{len(rows)} · 남은 시간 약 {el * (len(rows) - i) / 60:.0f}분", flush=True)
        print(f"{name} 끝 → {path}", flush=True)


if __name__ == "__main__":
    main()
