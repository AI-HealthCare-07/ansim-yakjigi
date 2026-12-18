"""클로바(HCX-007)로 쉬운 설명 2차 검사(12/18).

규칙 검사기를 통과한 결과를 원문과 비교해 '뜻이 바뀐 곳'을 찾는다. 사람이 확인할 목록을 만든다.
  - 보내는 것: 식약처 원문과 모델이 바꾼 문장뿐(사용자 정보는 보내지 않는다).
  - 이어 하기: 결과 파일에 이미 있는 건 다시 보내지 않는다.
  - 속도: --per-hour 로 시간당 건수를 제한한다(기본 600건 = 6초에 1건).
사용(Mac 터미널, 외부 접속 필요):
  uv run python scripts/clova_review.py models/easy_lora_v2/eval_dedup/scored_etc.jsonl --limit 10
  uv run python scripts/clova_review.py models/easy_lora_v2/eval_dedup/scored_etc.jsonl
결과: 같은 폴더 clova_review/ 에 review_<이름>.jsonl, flagged_<이름>.csv(사람 확인용)
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import ssl
import sys
import time
import urllib.error
import urllib.request
import uuid
from pathlib import Path

try:  # Mac 기본 python3 는 인증서 묶음이 없어 HTTPS 가 실패한다(12/18) → certifi 가 있으면 그것을 쓴다
    import certifi
    SSL_CTX = ssl.create_default_context(cafile=certifi.where())
except ImportError:
    SSL_CTX = ssl.create_default_context()

URL = "https://clovastudio.stream.ntruss.com/v3/chat-completions/HCX-007"
PRICE_IN, PRICE_OUT = 1.25, 5.0  # 원 / 1,000토큰 (12/18 요금표, VAT 별도)
KINDS = ["단위", "숫자", "부정", "대상", "빠짐", "추가", "낱말", "기타"]
SCHEMA = {
    "type": "object",
    "properties": {
        "verdict": {"type": "string", "enum": ["같음", "다름", "모호"]},
        "problems": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "kind": {"type": "string", "enum": KINDS},
                    "changed": {"type": "string"},
                    "original": {"type": "string"},
                },
                "required": ["kind", "changed", "original"],
            },
        },
    },
    "required": ["verdict", "problems"],
}
SYSTEM = """당신은 의약품 안내문 검수자입니다. [원문]은 식약처 허가 문서이고, [바꾼 글]은 원문을 쉬운 말로 옮긴 것입니다.
[바꾼 글]이 [원문]과 뜻이 같은지만 판단합니다. 쉬운 말로 바꾼 것 자체는 문제가 아닙니다.
다음 중 하나라도 있으면 '다름'입니다.
- 단위: 용량 단위가 바뀜(㎍↔mg, 시간↔mL 등)
- 숫자: 원문에 없는 숫자나 다른 숫자
- 부정: 해야 함↔하지 말아야 함, 금기↔가능처럼 뜻이 뒤집힘
- 대상: 성인↔소아, 임부·수유부 등 대상이 바뀜
- 빠짐: 주의·금기·조건(예: '의사와 상의')이 빠져 위험해짐
- 추가: 원문에 없는 효능·주의·조언을 지어냄
- 낱말: 이상하거나 뜻이 다른 낱말(예: 유지량→취업량)
확신이 없으면 '모호'로 답합니다. 문제마다 바뀐 부분(changed)과 원문의 해당 부분(original)을 짧게 적습니다. '같음'이면 problems는 빈 배열입니다."""


def api_key() -> str:
    k = os.getenv("CLOVA_STUDIO_API_KEY", "")
    if not k and Path(".env").exists():
        for line in Path(".env").read_text(encoding="utf-8").splitlines():
            if line.startswith("CLOVA_STUDIO_API_KEY="):
                k = line.split("=", 1)[1].strip().strip("'\"")
    if not k:
        sys.exit("CLOVA_STUDIO_API_KEY 가 없어요(.env 확인)")
    return k


def ask(key: str, src: str, out: str) -> dict:
    body = {
        "messages": [
            {"role": "system", "content": SYSTEM},
            {"role": "user", "content": f"[원문]\n{src}\n\n[바꾼 글]\n{out}"},
        ],
        "thinking": {"effort": "none"},
        "responseFormat": {"type": "json", "schema": SCHEMA},
        "temperature": 0.1,
        "seed": 7,
        "maxCompletionTokens": 600,
    }
    req = urllib.request.Request(
        URL, data=json.dumps(body).encode("utf-8"), method="POST",
        headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json",
                 "X-NCP-CLOVASTUDIO-REQUEST-ID": uuid.uuid4().hex})
    for attempt in range(4):
        try:
            with urllib.request.urlopen(req, timeout=60, context=SSL_CTX) as r:
                d = json.loads(r.read().decode("utf-8"))
            res = d["result"]
            j = json.loads(res["message"]["content"])
            return {"verdict": j.get("verdict", "모호"), "problems": j.get("problems", []), "usage": res.get("usage", {})}
        except urllib.error.HTTPError as e:
            msg = e.read().decode("utf-8", "replace")[:300]
            if e.code == 429 and attempt < 3:
                time.sleep(20 * (attempt + 1))
                continue
            return {"verdict": "오류", "problems": [], "error": f"HTTP {e.code} {msg}", "usage": {}}
        except (urllib.error.URLError, TimeoutError, ValueError, KeyError) as e:
            if attempt < 3:
                time.sleep(5)
                continue
            return {"verdict": "오류", "problems": [], "error": str(e)[:300], "usage": {}}
    return {"verdict": "오류", "problems": [], "error": "재시도 초과", "usage": {}}


def row_id(p: dict) -> str:
    return f"{p.get('item_seq')}|{p.get('task')}"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("scored", help="score_easy_eval.py 가 만든 scored_*.jsonl")
    ap.add_argument("--all", action="store_true", help="규칙 검사에 걸린 것도 보냄(기본: 통과분만)")
    ap.add_argument("--limit", type=int, default=0, help="이번에 보낼 최대 건수(0=전부)")
    ap.add_argument("--per-hour", type=int, default=600, help="시간당 최대 건수")
    ap.add_argument("--dry", action="store_true", help="보내지 않고 대상 건수만 확인")
    a = ap.parse_args()

    src_path = Path(a.scored)
    name = src_path.stem.replace("scored_", "")
    out_dir = src_path.parent / "clova_review"
    out_dir.mkdir(exist_ok=True)
    out_path = out_dir / f"review_{name}.jsonl"
    done = set()
    if out_path.exists():
        for line in out_path.open(encoding="utf-8"):
            r = json.loads(line)
            if r["verdict"] != "오류":
                done.add(r["id"])

    rows = [json.loads(x) for x in src_path.open(encoding="utf-8")]
    todo = [p for p in rows if (a.all or p.get("form_ok")) and p.get("output") and row_id(p) not in done]
    if a.limit:
        todo = todo[: a.limit]
    print(f"대상 {len(todo)}건 (이미 끝난 {len(done)}건 제외), 시간당 {a.per_hour}건 → 약 {len(todo) * 60 / a.per_hour:.0f}분")
    if a.dry or not todo:
        return

    key, gap = api_key(), 3600 / a.per_hour
    tin = tout = 0
    with out_path.open("a", encoding="utf-8") as f:
        fails = 0
        for i, p in enumerate(todo, 1):
            t0 = time.time()
            r = ask(key, p["source"], p["output"])
            u = r.pop("usage")
            tin, tout = tin + u.get("promptTokens", 0), tout + u.get("completionTokens", 0)
            rec = {"id": row_id(p), "item_seq": p.get("item_seq"), "item_name": p.get("item_name"), "task": p.get("task"),
                   **r, "source": p["source"], "output": p["output"]}
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
            f.flush()
            mark = "" if r["verdict"] == "같음" else f"  ← {r['verdict']} {[x.get('kind') for x in r['problems']]} {r.get('error', '')[:80]}"
            print(f"[{i}/{len(todo)}] {str(p.get('item_name'))[:18]} {p.get('task')}{mark}")
            fails = fails + 1 if r["verdict"] == "오류" else 0
            if fails >= 3:
                print("오류가 3건 연속이라 멈춰요. 위 오류 메시지를 확인하세요.")
                break
            time.sleep(max(0.0, gap - (time.time() - t0)))

    allrec = [json.loads(x) for x in out_path.open(encoding="utf-8")]
    last = {}
    for r in allrec:
        last[r["id"]] = r
    flagged = [r for r in last.values() if r["verdict"] in ("다름", "모호", "오류")]
    with (out_dir / f"flagged_{name}.csv").open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(["판정", "문제 종류", "약", "항목", "바뀐 부분", "원문 부분", "사람 확인(맞음/틀림)", "메모"])
        for r in flagged:
            ps = r["problems"] or [{}]
            w.writerow([r["verdict"], ", ".join(x.get("kind", "") for x in ps), r["item_name"], r["task"],
                        " / ".join(x.get("changed", "") for x in ps), " / ".join(x.get("original", "") for x in ps), "", r.get("error", "")])
    cnt = {v: sum(r["verdict"] == v for r in last.values()) for v in ("같음", "다름", "모호", "오류")}
    won = tin / 1000 * PRICE_IN + tout / 1000 * PRICE_OUT
    print(f"\n누적 {len(last)}건: {cnt} · 이번 토큰 입력 {tin:,} 출력 {tout:,} ≈ {won:,.0f}원(VAT 별도)")
    print(f"사람 확인 목록: {out_dir / f'flagged_{name}.csv'} ({len(flagged)}건)")


if __name__ == "__main__":
    main()
