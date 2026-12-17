"""MPS 학습 점검(12/17). 단계마다 기록을 남겨 어디서 멈추는지 본다. 결과: models/easy_lora/diag.txt"""
import sys
import time
from pathlib import Path

import torch

LOG = Path("models/easy_lora/diag.txt")
LOG.parent.mkdir(parents=True, exist_ok=True)
attn = sys.argv[1] if len(sys.argv) > 1 else "sdpa"


def say(m):
    with LOG.open("a", encoding="utf-8") as f:
        f.write(f"{time.strftime('%H:%M:%S')} [{attn}] {m}\n")
    print(m, flush=True)


import transformers  # noqa: E402

say(f"torch {torch.__version__} · transformers {transformers.__version__} · mps {torch.backends.mps.is_available()}")
x = torch.randn(256, 256, device="mps", requires_grad=True)
(x @ x).sum().backward()
say("1 작은 계산·역전파 OK")
from transformers import AutoModelForCausalLM, AutoTokenizer  # noqa: E402

tok = AutoTokenizer.from_pretrained("Qwen/Qwen2.5-1.5B-Instruct")
m = AutoModelForCausalLM.from_pretrained("Qwen/Qwen2.5-1.5B-Instruct", torch_dtype=torch.float32, attn_implementation=attn).to("mps")
say("2 모델 불러오기 OK")
ids = tok("안녕하세요. 이 약은 감기에 씁니다.", return_tensors="pt")["input_ids"].to("mps")
with torch.no_grad():
    m(input_ids=ids)
say("3 순전파 OK")
from peft import LoraConfig, get_peft_model  # noqa: E402

m.gradient_checkpointing_enable()
m.enable_input_require_grads()
m = get_peft_model(m, LoraConfig(r=16, lora_alpha=32, task_type="CAUSAL_LM", target_modules=["q_proj", "v_proj"]))
m(input_ids=ids, labels=ids).loss.backward()
say("4 LoRA 역전파(체크포인트 켬) OK")
