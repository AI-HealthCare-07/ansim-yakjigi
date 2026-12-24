"""심평원 자료에서 항암 병용 조합을 뽑는다(2026-12-24).

입력: data/raw/hira_notice/ (공고책자 2026.12.1., 허가초과 항암요법 2026.11.18.), data/raw/atc/AtcIndex.xlsx
출력: data/processed/approval_1224/regimens.json, regimens_review.json(성분을 모두 알아보지 못해 대조에 쓰지 않는 행)
원칙: '+'로 이은 성분을 모두 알아본 조합만 쓴다. 하나라도 모르면 검토 목록으로 보낸다. 승인 여부는 판정하지 않는다.
"""
import itertools
import json
import re
from collections import Counter
from pathlib import Path

import openpyxl
import pdfplumber

RAW, OUT = Path("data/raw"), Path("data/processed/approval_1224")
XLSX = RAW / "hira_notice/사전신청요법_불승인요법_261118.xlsx"
BOOK = RAW / "hira_notice/공고책자_20261201.pdf"
ALIAS = {
    "5-fu": "fluorouracil", "5fu": "fluorouracil", "fu": "fluorouracil", "mtx": "methotrexate", "atra": "tretinoin",
    "all-trans retinoic acid": "tretinoin", "leucovorin": "folinic acid", "calcium folinate": "folinic acid", "lv": "folinic acid",
    "folinic acid": "folinic acid", "l-asparaginase": "asparaginase", "mitomycin c": "mitomycin", "mitomycin-c": "mitomycin",
    "adriamycin": "doxorubicin", "ara-c": "cytarabine", "vp-16": "etoposide", "il-2": "aldesleukin", "ts-1": "tegafur/gimeracil/oteracil",
    "s-1": "tegafur/gimeracil/oteracil", "uft": "tegafur/uracil", "t-dm1": "trastuzumab emtansine",
    "leuprolide": "leuprorelin", "dexamethasone": "dexamethasone", "prednisolone": "prednisolone", "prednisone": "prednisolone",
    "methylprednisolone": "methylprednisolone", "abiraterone acetate": "abiraterone", "imatinib mesylate": "imatinib",
    "zoledronic acid": "zoledronic acid", "celecoxib": "celecoxib", "arsenic trioxide": "arsenic trioxide",
    "nab-paclitaxel": "paclitaxel", "albumin-bound paclitaxel": "paclitaxel", "liposomal doxorubicin": "doxorubicin",
    "nanoliposomal irinotecan": "irinotecan", "carfilzomib": "carfilzomib", "trifluridine/tipiracil": "trifluridine/tipiracil",
}
FOLFOX, FOLFIRI = ["fluorouracil", "folinic acid", "oxaliplatin"], ["fluorouracil", "folinic acid", "irinotecan"]
CHOP = ["cyclophosphamide", "doxorubicin", "vincristine", "prednisolone"]
PROTOCOL = {
    "folfirinox": FOLFOX + ["irinotecan"], "folfoxiri": FOLFOX + ["irinotecan"], "folfox": FOLFOX, "folfiri": FOLFIRI,
    "xelox": ["capecitabine", "oxaliplatin"], "capox": ["capecitabine", "oxaliplatin"],
    "r-chop": ["rituximab"] + CHOP, "chop": CHOP,
}
PLATINUM = ["cisplatin", "carboplatin"]


def load_names() -> dict[str, str]:
    ws = openpyxl.load_workbook(RAW / "atc/AtcIndex.xlsx", read_only=True, data_only=True).worksheets[0]
    names = {}
    for r in ws.iter_rows(values_only=True):
        code, name = str(r[0] or ""), str(r[1] or "").strip().lower()
        if len(code) == 7 and code[:3] in ("L01", "L02", "L04") and " and " not in name and "," not in name and "combination" not in name:
            names[name] = name
    names.update(ALIAS)
    return names


NAMES = load_names()
RX = re.compile(r"(?<![a-z0-9])(?:m?(?P<p>%s)[0-9]*|(?P<plat>platinum)|(?P<n>%s))(?![a-z])" % (
    "|".join(sorted(map(re.escape, PROTOCOL), key=len, reverse=True)),
    "|".join(sorted(map(re.escape, NAMES), key=len, reverse=True))))
OR = re.compile(r"\bor\b|또는|혹은")
SPLIT = re.compile(r"followed by|→|이후|후 |\bthen\b|\bvs\b|순차")


def clean(t: str) -> str:
    t = re.sub(r"\(제\s*20.*?\)|개정\s*제?\s*20[^)\n]*\)?", " ", t, flags=re.S)
    t = re.sub(r"주\s?\d+\)?|\(\s*(?:\d+/100|비급여)\s*\)", " ", t)
    return re.sub(r"\s+", " ", t).lower()


def parse(text: str) -> tuple[list[list[str]], bool]:
    """(조합 목록, 모두 알아봤는지). 조합 하나는 성분 이름 정렬 목록."""
    text = clean(text)
    if "+" not in text or SPLIT.search(text) or "±" in text:
        return [], False
    slots = []
    for part in text.split("+"):
        hits = list(RX.finditer(part))
        if not hits:
            return [], False
        if hits[0]["p"]:
            slots.append([PROTOCOL[hits[0]["p"]]])
            continue
        if hits[0]["plat"]:
            slots.append([[x] for x in PLATINUM])
            continue
        found = list(dict.fromkeys(NAMES[h["n"]] for h in hits if h["n"]))
        # 따옴표가 든 '또는'은 요법 두 개를 이은 문장이라 조합으로 보지 않는다
        if len(found) > 1 and (not OR.search(part) or re.search(r"[\"'“”‘’]", part)):
            return [], False
        slots.append([[x] for x in found])
    combos = {tuple(sorted(set(itertools.chain(*c)))) for c in itertools.product(*slots)}
    if len({len(c) for c in combos}) > 1:  # 요법 두 개를 이은 문장
        return [], False
    return [list(c) for c in sorted(combos) if len(c) > 1], True


def sheet_rows(title: str, key: str):
    ws = next(w for w in openpyxl.load_workbook(XLSX, data_only=True) if w.title.startswith(title))
    rows = [list(r) for r in ws.iter_rows(values_only=True)]
    for i, r in enumerate(rows):
        head = [re.sub(r"\s", "", str(x or "")) for x in r]
        if key in head and "항암화학요법" in head:
            break
    for r in rows[i + 1:]:
        d = {h: str(v).strip() for h, v in zip(head, r) if h and v is not None}
        if d.get("항암화학요법"):
            yield d


def book_rows():
    with pdfplumber.open(BOOK) as pdf:
        for no, page in enumerate(pdf.pages, 1):
            for table in page.extract_tables():
                for row in table:
                    cells = [c for c in row if c]
                    for j, c in enumerate(cells):
                        if "+" in c and RX.search(clean(c)):
                            yield {"page": no, "regimen": c, "target": " / ".join(cells[j + 1:])[:600]}
                            break


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    src = [("NOTICE", r["regimen"], {"page": r["page"], "target": r["target"]}) for r in book_rows()]
    src += [("OFFLABEL_OK", r["항암화학요법"], {"code": r.get("요법코드"), "cancer": r.get("암종"), "target": r.get("투여대상"),
             "line": r.get("투여단계")}) for r in sheet_rows("인정", "요법코드")]
    src += [("OFFLABEL_NO", r["항암화학요법"], {"no": r.get("연번"), "cancer": r.get("암종"), "reason": r.get("불인정사유")})
            for r in sheet_rows("불승인", "연번")]
    ok, review, stat = [], [], Counter()
    for kind, text, meta in src:
        if "+" not in text:
            stat[kind, "병용 표기 없음"] += 1
            continue
        combos, complete = parse(text)
        rec = {"kind": kind, "regimen": re.sub(r"\s+", " ", text), **meta}
        if complete and combos:
            ok.append({**rec, "combos": combos})
        else:
            review.append(rec)
        stat[kind, "추출" if complete and combos else "검토 필요"] += 1
    (OUT / "regimens.json").write_text(json.dumps(ok, ensure_ascii=False, indent=1), encoding="utf-8")
    (OUT / "regimens_review.json").write_text(json.dumps(review, ensure_ascii=False, indent=1), encoding="utf-8")
    for k, v in sorted(stat.items()):
        print(*k, v)
    sets = {k: {tuple(c) for r in ok if r["kind"] == k for c in r["combos"]} for k in ("NOTICE", "OFFLABEL_OK", "OFFLABEL_NO")}
    print({k: len(v) for k, v in sets.items()})
    print("불승인이면서 공고 또는 인정에도 있는 조합:", len(sets["OFFLABEL_NO"] & (sets["NOTICE"] | sets["OFFLABEL_OK"])))


if __name__ == "__main__":
    main()
