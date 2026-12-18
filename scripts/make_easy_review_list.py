"""'쓰임'(EE) 쉬운 설명 사람 확인 목록 만들기(12/18).
규칙 검사를 통과한 '쓰임'만 모으고, 클로바 2차 검사 결과가 있으면 붙인다. 클로바가 걸러 낸 것을 위로 올린다.
사람이 '확인' 칸에 O(맞음)/X(틀림)를 적는다. O 인 것만 서비스에 쓴다(사람이 확인한 것만 내보낸다).
  python3 scripts/make_easy_review_list.py models/easy_lora_v2/eval_dedup
결과: <폴더>/review_list_쓰임.csv (엑셀에서 바로 열림)
"""
import csv
import json
import sys
from pathlib import Path

d = Path(sys.argv[1] if len(sys.argv) > 1 else "models/easy_lora_v2/eval_dedup")
clova = {}
for p in (d / "clova_review").glob("review_*.jsonl"):
    for line in p.open(encoding="utf-8"):
        r = json.loads(line)
        clova[r["id"]] = r  # 마지막 판정이 남는다

rows = []
for name, group in (("test", "일반약"), ("etc", "전문약")):
    path = d / f"scored_{name}.jsonl"
    if not path.exists():
        continue
    for line in path.open(encoding="utf-8"):
        p = json.loads(line)
        if p.get("task") != "EE" or not p.get("form_ok"):
            continue
        c = clova.get(f"{p.get('item_seq')}|EE")
        verdict = c["verdict"] if c else "검사 전"
        probs = " / ".join(f"{x.get('kind')}: {x.get('changed')} ← {x.get('original')}" for x in (c or {}).get("problems", []))
        rows.append({"순서키": {"다름": 0, "모호": 1, "오류": 2, "검사 전": 3, "같음": 4}.get(verdict, 3),
                     "구분": group, "약": p.get("item_name"), "품목코드": p.get("item_seq"),
                     "원문(식약처)": p["source"], "쉬운 말(모델)": p["output"],
                     "클로바 판정": verdict, "클로바가 짚은 곳": probs, "확인(O/X)": "", "메모": ""})

rows.sort(key=lambda r: (r["순서키"], r["구분"], str(r["약"])))
out = d / "review_list_쓰임.csv"
with out.open("w", encoding="utf-8-sig", newline="") as f:
    w = csv.DictWriter(f, fieldnames=[k for k in rows[0] if k != "순서키"], extrasaction="ignore")
    w.writeheader()
    w.writerows(rows)
cnt = {}
for r in rows:
    cnt[r["클로바 판정"]] = cnt.get(r["클로바 판정"], 0) + 1
print(f"'쓰임' 규칙 통과 {len(rows)}건 → {out}  클로바: {cnt}")
