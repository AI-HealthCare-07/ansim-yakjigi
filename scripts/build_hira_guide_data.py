"""안내서가 쓰는 심평원 사례 자료를 만든다(2026-12-24). 실행: uv run --with openpyxl --with pdfplumber python scripts/build_hira_guide_data.py

입력: build_regimen_combos.py가 만든 regimens.json, 심평원 엑셀 2종, 공고책자, 식약처 허가 상세
출력: app/data/hira_approval.json
  seq_ingr   품목번호 → 영문 성분(아래 자료에 나오는 성분만)
  regimens   항암 요법(공고 NOTICE·인정 OK·불승인 NO)
  general    일반약 허가초과 비급여 사례(성분 → 승인·불승인)
  anticancer 허가 자료에 ATC 코드가 없는 항암제 품목번호, severe 먹는 면역억제제 품목번호
"""
import ast
import json
import re
import subprocess
import sys
from collections import defaultdict
from pathlib import Path

import openpyxl

sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_regimen_combos import BOOK, NAMES, RAW, RX, clean, sheet_rows  # noqa: E402

OUT = Path("app/data/hira_approval.json")
SALT = re.compile(r"\b(hydrochloride|hydrate|dihydrate|monohydrate|hemihydrate|mesylate|mesilate|citrate|phosphate|acetate|sodium|potassium|calcium|maleate|malate|fumarate|tosylate|"
                  r"sulfate|bisulfate|besylate|succinate|tartrate|bromide|chloride|micronized|dimethyl|sulfoxide|sulfoxde|propanediol|esilate|esylate|dimaleate|ditosylate|"
                  r"hydrobromide|olamine|hcl|anhydrous|formate|l-proline|bis|hydrogen)\b")
ALIAS = {"mycophenolate mofetil": "mycophenolic acid", "mycophenolate mofeti": "mycophenolic acid", "mycophenolate": "mycophenolic acid", "divalproex": "valproic acid", "valproate": "valproic acid",
         "leuprolide": "leuprorelin", "prednisone": "prednisolone", "cyclosporine": "ciclosporin", "microemulsion cyclosporine": "ciclosporin", "ciclosporin": "ciclosporin", "abiraterone": "abiraterone"}
SEVERE_ATC = ("L04AA06", "L04AD02", "L04AF", "L04AA29", "L04AA32", "L04AA37", "L04AA44")  # 먹는 면역억제제(이식·류마티스·건선·궤양성 대장염)
ORAL = re.compile(r"정|캡슐|현탁|과립|시럽")


def base(name):
    n = re.sub(r"\(as [^)]*\)|\([^)]*\)|\d+%?|powder|granule|[가-힣]+|enteric.*|citric acid", " ", str(name or "").lower())
    n = re.sub(r"\s+", " ", SALT.sub(" ", n)).strip(" ,.-")
    return ALIAS.get(n, NAMES.get(n, n))


def page_cancer():
    """공고책자 쪽 → 암종(각 장 첫 쪽의 '번호 암종(영문)' 제목으로 찾는다)."""
    text = subprocess.run(["pdftotext", "-layout", str(BOOK), "-"], capture_output=True, check=True).stdout.decode("utf-8", "ignore").split("\f")
    out, cur, no = {}, None, 0
    for i, p in enumerate(text, 1):
        m = re.search(r"^\s*(\d{1,2})\s{3,}([가-힣]+)\([A-Z][A-Za-z' &-]+\)", p, re.M)
        if i > 40 and m and int(m[1]) == no + 1 or (i > 40 and m and no < int(m[1]) <= no + 3 and m[2].endswith(("암", "종", "양", "병", "증", "군"))):
            no, cur = int(m[1]), m[2]
        out[i] = cur if i < 187 else None  # 뒤쪽 부록은 표 안에 암종이 따로 있다
    return out


def main():
    pc = page_cancer()
    reg = []
    for r in json.loads(Path("data/processed/approval_1224/regimens.json").read_text(encoding="utf-8")):
        txt = re.sub(r"\s+", " ", r["regimen"])
        dates = re.findall(r"(20\d\d)\.\s*(\d{1,2})\.\s*(\d{1,2})", txt)
        eff = "%s-%02d-%02d" % (dates[0][0], int(dates[0][1]), int(dates[0][2])) if r["kind"] == "NOTICE" and len(dates) == 1 and "개정" not in txt else None
        name = re.sub(r"\(?\s*(?:개정)?\s*제\s*\d{4}.*$", "", txt).strip(" (") if r["kind"] == "NOTICE" else txt
        cancer = pc.get(r.get("page")) if r["kind"] == "NOTICE" else r.get("cancer")
        reg.append({"k": {"NOTICE": "NOTICE", "OFFLABEL_OK": "OK", "OFFLABEL_NO": "NO"}[r["kind"]], "c": r["combos"], "n": name[:240], "d": re.sub(r"\s+", " ", cancer or "").strip()[:120],
                    "t": re.sub(r"\s+", " ", r.get("target") or "").strip()[:260], "l": r.get("line") or "", "w": re.sub(r"\s+", " ", r.get("reason") or ""), "e": eff, "no": r.get("no") or r.get("code") or f"{r.get('page')}쪽"})
    for t, key, k in (("불승인", "연번", "NO"), ("인정", "요법코드", "OK")):  # 단독 요법: 성분이 하나뿐인 행만
        for r in sheet_rows(t, key):
            x = r["항암화학요법"]
            hits = {NAMES[m["n"]] for m in RX.finditer(clean(x)) if m["n"]}
            if "+" in x or len(hits) != 1 or any(m["p"] or m["plat"] for m in RX.finditer(clean(x))):
                continue
            reg.append({"k": k, "c": [[next(iter(hits))]], "n": re.sub(r"\s+", " ", x)[:240], "d": re.sub(r"\s+", " ", r.get("암종", "")), "t": re.sub(r"\s+", " ", r.get("투여대상", ""))[:260],
                        "l": r.get("투여단계", ""), "w": re.sub(r"\s+", " ", r.get("불인정사유", "")), "e": None, "no": r.get(key)})
    gen = defaultdict(list)
    wb = openpyxl.load_workbook(RAW / "hira_notice/허가초과_승인불승인_26.9월.xlsx", data_only=True)
    for ws in wb:
        ok = ws.title.startswith("승인")
        for r in ws.iter_rows(values_only=True):
            r = r[-10:]
            if not str(r[0] or "").strip().isdigit():
                continue
            for part in {base(x) for x in str(r[2] or "").split(",")}:
                if part:
                    gen[part].append({"k": "OK" if ok else "NO", "y": str(r[1] or "").strip(), "t": re.sub(r"\s+", " ", str(r[4] or "")).replace("○ 대상환자 기준", "").strip()[:260],
                                      "r": str(r[8] or "").strip(), "w": re.sub(r"\s+", " ", str(r[9] or "")).strip()[:120], "no": str(r[0]).strip()})
    for k in sorted(gen):  # 'x 염' 꼴로 남은 이름은 짧은 이름에 합친다
        short = next((w for w in gen if w != k and len(w) > 5 and k.startswith(w + " ")), None)
        if short:
            gen[short] += gen.pop(k)
    want = {c for r in reg for x in r["c"] for c in x} | set(gen)
    seq, anti, severe = {}, [], []
    anti_names = set()
    rows = []
    with open("data/raw/permit_detail/detail.jsonl", encoding="utf-8") as f:
        for line in f:
            r = json.loads(line)["row"]
            r = ast.literal_eval(r) if isinstance(r, str) else r
            if r:
                rows.append((str(r["ITEM_SEQ"]), str(r["ITEM_NAME"] or ""), str(r.get("ATC_CODE") or "").strip(), str(r.get("MAIN_INGR_ENG") or "")))
    for _, _, atc, ing in rows:
        if atc.startswith(("L01", "L02")) and "/" not in ing:
            anti_names.add(base(ing))
    anti_names -= {"", "methotrexate", "mitomycin"}
    long = sorted((w for w in want if len(w) > 6), key=len, reverse=True)

    def norm(x):
        b = base(x)
        return b if b in want else next((w for w in long if b.startswith(w)), b)

    for s, n, atc, ing in rows:
        parts = sorted({norm(x) for x in ing.split("/") if x.strip()})
        if parts and any(p in want for p in parts):
            seq[s] = parts
        if not atc and parts and any(p in anti_names for p in parts) and ORAL.search(n) and "연고" not in n and "크림" not in n:
            anti.append(s)
        if atc.startswith(SEVERE_ATC) and ORAL.search(n) and not re.search(r"연고|크림|주사|점안", n):
            severe.append(s)
        if not atc and parts and parts[0] in {"tacrolimus", "mycophenolic acid", "tofacitinib", "upadacitinib", "baricitinib", "apremilast"} and ORAL.search(n) and not re.search(r"연고|크림|주사|점안", n):
            severe.append(s)
    OUT.write_text(json.dumps({"source": {"NOTICE": "심평원 공고 제2026-266호(2026.12.1. 시행)", "OK": "심평원 허가초과 항암요법 인정 목록(2026.11.18.)", "NO": "심평원 허가초과 항암요법 불승인 목록(2026.11.18.)",
                                          "GEN": "심평원 허가초과 약제 비급여 사용 사례(2026.9.)"}, "seq_ingr": seq, "regimens": reg, "general": gen, "anticancer": sorted(set(anti)), "severe": sorted(set(severe))},
                              ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(OUT.stat().st_size // 1024, "KB", {"품목": len(seq), "요법": len(reg), "시행일": sum(bool(r["e"]) for r in reg), "일반약 성분": len(gen), "항암 보완": len(set(anti)), "면역억제": len(set(severe))})
    print("공고 암종 없음", sum(r["k"] == "NOTICE" and not r["d"] for r in reg), sorted({r["d"] for r in reg if r["k"] == "NOTICE"}))


if __name__ == "__main__":
    main()
