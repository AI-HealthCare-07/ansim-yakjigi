"""쉬운 약 설명 학습용 짝 만들기(12/16).

입력(공공 자료만): 식약처 허가 원문(permit_detail/detail.jsonl의 효능·용법·주의) → 출력: 식약처 e약은요(사람이 쓴 일반인용 설명).
- Claude 등 AI가 쓴 글은 정답으로 쓰지 않는다. 이용자 업로드 서류도 쓰지 않는다.
- 같은 성분 제품끼리 글이 거의 같아서, 성분 묶음 단위로 train/dev/test를 나눈다(새는 것 방지).
- 출력: data/processed/easy_pairs/{train,dev,test}.jsonl  (data/는 git에 올리지 않음)
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

import openpyxl

RAW = Path("data/raw")
OUT = Path("data/processed/easy_pairs")
TAG = re.compile(r"<[^>]+>")
LIMIT = {"EE": 900, "UD": 1100, "NB": 1600}
TARGET_LIMIT = {"EE": 400, "UD": 500, "NB": 600}
TASK = {"EE": "이 약을 어디에 쓰는지", "UD": "이 약을 어떻게 먹는지", "NB": "이 약을 먹을 때 주의할 점"}


def clean_doc(xml: str | None) -> str:
    if not xml:
        return ""
    t = re.sub(r"<!\[CDATA\[(.*?)\]\]>", r"\1", xml, flags=re.S)
    t = re.sub(r"<ARTICLE title=\"([^\"]+)\"", r"\n\1\n<x", t)
    t = TAG.sub(" ", t).replace("&nbsp;", " ").replace("\xa0", " ")
    t = re.sub(r"[ \t]+", " ", t)
    return re.sub(r"\n\s*\n+", "\n", t).strip()


def clean_easy(t: str | None) -> str:
    t = (t or "").replace("\xa0", " ")
    t = re.sub(r"[ \t]+", " ", t)
    return re.sub(r"\n\s*\n+", "\n", t).strip()


def cut(t: str, n: int) -> str:
    if len(t) <= n:
        return t
    s = t[:n]
    k = max(s.rfind("다."), s.rfind("요."), s.rfind("\n"))
    return s[: k + 2].strip() if k > n * 0.5 else s.strip()


def load_easy() -> dict[str, dict]:
    ws = openpyxl.load_workbook(RAW / "e_drug_data_all.xlsx", read_only=True).active
    rows = ws.iter_rows(values_only=True)
    h = next(rows)
    out = {}
    for r in rows:
        d = dict(zip(h, r, strict=False))
        if d.get("itemSeq"):
            out[str(d["itemSeq"])] = d
    return out


def support(tgt: str, src: str, n: int = 3) -> float:
    """정답 글자 3-gram 중 원문에 있는 비율. 낮으면 정답이 원문 밖 내용을 담고 있다(지어내기를 배우게 됨)."""
    t, s = re.sub(r"\s+", "", tgt), re.sub(r"\s+", "", src)
    g = [t[i:i + n] for i in range(max(0, len(t) - n + 1))]
    sg = {s[i:i + n] for i in range(max(0, len(s) - n + 1))}
    return sum(x in sg for x in g) / max(len(g), 1)


def main() -> None:  # noqa: C901
    ap = argparse.ArgumentParser()
    ap.add_argument("--tasks", default="EE,UD,NB")
    ap.add_argument("--out", default=str(OUT))
    ap.add_argument("--min-support", type=float, default=0.0, help="v2: 0.7")
    ap.add_argument("--max-src", type=int, default=0, help="v2: 원문을 자르지 않고 이 글자 수를 넘는 짝은 버림(0이면 예전처럼 자름)")
    a = ap.parse_args()
    tasks = a.tasks.split(",")
    out_dir = Path(a.out)
    easy = load_easy()
    print("e약은요 약", len(easy), file=sys.stderr)
    pairs = []
    with open(RAW / "permit_detail/detail.jsonl", encoding="utf-8") as f:
        for line in f:
            m = re.search(r'"ITEM_SEQ":\s*"(\d+)"', line[:4000])
            if not m or m.group(1) not in easy:
                continue
            r = json.loads(line)["row"]
            e = easy[r["ITEM_SEQ"]]
            group = r.get("MAIN_ITEM_INGR") or r.get("INGR_NAME") or r["ITEM_SEQ"]
            srcs = {"EE": r.get("EE_DOC_DATA"), "UD": r.get("UD_DOC_DATA"), "NB": r.get("NB_DOC_DATA")}
            tgts = {"EE": e.get("efcyQesitm"), "UD": e.get("useMethodQesitm"),
                    "NB": "\n".join(x for x in (e.get("atpnWarnQesitm"), e.get("atpnQesitm")) if x)}
            for k in tasks:
                src, tgt = clean_doc(srcs[k]), clean_easy(tgts[k])
                if len(src) < 10 or len(tgt) < 10:
                    continue
                if a.max_src:
                    if len(src) > a.max_src or len(tgt) > TARGET_LIMIT[k] * 2:
                        continue
                    if support(tgt, src) < a.min_support:
                        continue
                    pairs.append({"item_seq": r["ITEM_SEQ"], "item_name": r["ITEM_NAME"], "group": group,
                                  "etc_otc": r.get("ETC_OTC_CODE"), "task": k, "source": src, "target": tgt})
                    continue
                pairs.append({"item_seq": r["ITEM_SEQ"], "item_name": r["ITEM_NAME"], "group": group,
                              "etc_otc": r.get("ETC_OTC_CODE"), "task": k,
                              "source": cut(src, LIMIT[k]), "target": cut(tgt, TARGET_LIMIT[k])})
    seen, uniq = set(), []
    for p in pairs:
        key = (p["task"], p["source"], p["target"])
        if key not in seen:
            seen.add(key)
            uniq.append(p)
    out_dir.mkdir(parents=True, exist_ok=True)
    files = {s: open(out_dir / f"{s}.jsonl", "w", encoding="utf-8") for s in ("train", "dev", "test")}
    cnt = {s: 0 for s in files}
    for p in uniq:
        b = int(hashlib.sha256(p["group"].encode()).hexdigest(), 16) % 100
        s = "test" if b < 5 else "dev" if b < 10 else "train"
        files[s].write(json.dumps(p, ensure_ascii=False) + "\n")
        cnt[s] += 1
    for f in files.values():
        f.close()
    print("짝(중복 제거 전/후)", len(pairs), len(uniq), cnt, file=sys.stderr)


if __name__ == "__main__":
    main()
