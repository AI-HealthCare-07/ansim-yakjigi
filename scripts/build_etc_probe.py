"""전문의약품 시험 입력 만들기(12/17). e약은요가 없는 전문의약품은 정답이 없으므로 규칙 검사로만 본다.
시연 약(타그리소·졸로푸트) + 무작위 전문의약품 38개. 출력: data/processed/easy_pairs/etc_probe.jsonl"""
import json
import random
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from build_easy_pairs import LIMIT, clean_doc, cut, load_easy  # noqa: E402

easy = load_easy()
want = ("타그리소정80", "졸로푸트정50")
picked, pool = [], []
with open("data/raw/permit_detail/detail.jsonl", encoding="utf-8") as f:
    for line in f:
        if '"전문의약품"' not in line[:20000]:
            continue
        r = json.loads(line)["row"]
        if r["ITEM_SEQ"] in easy or r.get("CANCEL_DATE") or not all(r.get(k) for k in ("EE_DOC_DATA", "UD_DOC_DATA", "NB_DOC_DATA")):
            continue
        name = r["ITEM_NAME"].replace(" ", "")
        (picked if any(w in name for w in want) and len(picked) < 2 else pool).append(r)
random.Random(17).shuffle(pool)
rows = picked + pool[:38]
out = Path("data/processed/easy_pairs/etc_probe.jsonl")
with out.open("w", encoding="utf-8") as w:
    for r in rows:
        for k, x in (("EE", "EE_DOC_DATA"), ("UD", "UD_DOC_DATA"), ("NB", "NB_DOC_DATA")):
            src = clean_doc(r[x])
            if len(src) >= 10:
                w.write(json.dumps({"item_seq": r["ITEM_SEQ"], "item_name": r["ITEM_NAME"], "task": k,
                                    "source": cut(src, LIMIT[k]), "target": ""}, ensure_ascii=False) + "\n")
print(len(rows), [re.sub(r"\(.*", "", r["ITEM_NAME"]) for r in picked], file=sys.stderr)
