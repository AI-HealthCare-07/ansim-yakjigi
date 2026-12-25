"""가상 이용자 100명(12/24)의 서류 그림과 정답, 심평원 원문 근거를 만든다. 실행: uv run python scripts/persona_test_1224/make_cases.py"""
import json
import random
import re
import sys
from datetime import date
from pathlib import Path

import openpyxl

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
WORK = ROOT / "data/persona_test_1224"
sys.path[:0] = [str(HERE), str(ROOT / "scripts")]
from build_regimen_combos import sheet_rows  # noqa: E402
from make_demo_persona import bag, dx, font, rx  # noqa: E402
from personas import GROUPS, build  # noqa: E402

TODAY = date(2026, 12, 24)
# 성분 한글 표기 → (제품명에서 찾는 말, 공고·요법 자료의 영문 성분명)
ING = {
    "이매티닙": "imatinib", "오시머티닙": "osimertinib", "팔보시클립": "palbociclib", "레트로졸": "letrozole", "수니티닙": "sunitinib", "렌바티닙": "lenvatinib",
    "올라파립": "olaparib", "타크로리무스": "tacrolimus", "미코페놀레이트": "mycophenolic acid", "토파시티닙": "tofacitinib", "피르페니돈": "pirfenidone",
    "메트포르민": "metformin", "콜키신": "colchicine", "레비티라세탐": "levetiracetam", "소라페닙": "sorafenib", "테모졸로미드": "temozolomide",
    "카페시타빈": "capecitabine", "타목시펜": "tamoxifen", "이브루티닙": "ibrutinib", "아파티닙": "afatinib", "에베로리무스": "everolimus", "카보잔티닙": "cabozantinib",
    "크리조티닙": "crizotinib", "시클로포스파미드": "cyclophosphamide", "덱사메타손": "dexamethasone", "탈리도마이드": "thalidomide", "엑스메스탄": "exemestane",
    "레날리도마이드": "lenalidomide", "베네토클락스": "venetoclax", "다브라페닙": "dabrafenib", "트라메티닙": "trametinib", "아비라테론": "abiraterone",
    "프레드니솔론": "prednisolone", "멜팔란": "melphalan", "네라티닙": "neratinib", "다사티닙": "dasatinib", "아베마시클립": "abemaciclib", "라파티닙": "lapatinib",
    "포말리도마이드": "pomalidomide", "익사조밉": "ixazomib", "셀리넥서": "selinexor", "레고라페닙": "regorafenib", "게피티닙": "gefitinib", "파조파닙": "pazopanib",
    "룩소리티닙": "ruxolitinib", "옥시부티닌": "oxybutynin", "토피라메이트": "topiramate", "도네페질": "donepezil", "우파다시티닙": "upadacitinib",
    "엠파글리플로진": "empagliflozin", "가바펜틴": "gabapentin", "카르베딜롤": "carvedilol", "실데나필": "sildenafil", "쿠에티아핀": "quetiapine", "둘록세틴": "duloxetine",
    "바리시티닙": "baricitinib", "프레가발린": "pregabalin", "스피로노락톤": "spironolactone", "다파글리플로진": "dapagliflozin", "모다피닐": "modafinil", "미녹시딜": "minoxidil",
}
ALT = {"이매티닙": "이매티닙|이마티닙", "미코페놀레이트": "모페틸|셀셉트", "메트포르민": "^(글루파|다이아벡스|글루코파지)정", "게피티닙": "게피티닙|게피티니브|제피티닙|이레사", "프레드니솔론": "(?<!메틸)프레드니솔론정|소론도", "모다피닐": "프로비질|(?<!아)(?<!아르)모다피닐", "시클로포스파미드": "시클로포스파미드|사이클로포스파미드|알키록산", "엑스메스탄": "엑스메스탄|엑세메스탄|아로마신",
       "멜팔란": "멜팔란|알케란", "둘록세틴": "둘록세틴", "베네토클락스": "베네토클락스|벤클렉스타", "네라티닙": "네라티닙|너링스", "셀리넥서": "셀리넥서|엑스포비오",
       "익사조밉": "익사조밉|닌라로", "우파다시티닙": "우파다시티닙|유파다시티닙|린버크", "토파시티닙": "토파시티닙|젤잔즈", "바리시티닙": "바리시티닙|올루미언트", "룩소리티닙": "룩소리티닙|자카비",
       "아파티닙": "아파티닙|지오트립", "카보잔티닙": "카보잔티닙|카보메틱스", "실데나필": "파텐션", "미녹시딜": "미녹시딜", "에베로리무스": "아피니토"}
BAD = re.compile(r"수출|주사|주\d|주$|주\(|외용|겔|크림|연고|점안|패취|흡입|시럽|/|복합|듀오|메트서방|,")
CLINIC = ["(가상)새봄대학교병원", "(가상)한빛암센터", "(가상)푸른숲종합병원", "(가상)늘봄내과의원", "(가상)바른피부과의원"]
PHARM = ["(가상)햇살약국", "(가상)초록약국", "(가상)바른약국", "(가상)온누리약국"]


def age_of(b):
    b = date.fromisoformat(b)
    return TODAY.year - b.year - ((TODAY.month, TODAY.day) < (b.month, b.day))


def rrn(birth, sex):
    b = date.fromisoformat(birth)
    return f"{b:%y%m%d}-{('1' if sex == 'M' else '2') if b.year < 2000 else ('3' if sex == 'M' else '4')}******"


def fit(name):
    """서류 그림의 약 이름 칸(약 470px)을 넘으면 괄호 안 성분명을 빼고 적는다. 투약량 칸과 겹치면 글자 읽기 결과를 평가할 수 없다."""
    return name if font(30).getlength(name) <= 470 else name.split("(")[0].strip()


def products():
    """식약처 허가 상세에서 먹는 약 이름만 모은다."""
    out = []
    with open(ROOT / "data/raw/permit_detail/detail.jsonl", encoding="utf-8") as f:
        for line in f:
            r = json.loads(line).get("row") or {}
            if isinstance(r, str):
                r = __import__("ast").literal_eval(r)
            n = str(r.get("ITEM_NAME") or "").strip()
            if n and re.search(r"정|캡슐", n) and not r.get("CANCEL_DATE"):
                out.append((str(r.get("ITEM_SEQ")), n))
    return out


def approvals(title):
    ws = openpyxl.load_workbook(ROOT / "data/raw/hira_notice/허가초과_승인불승인_26.9월.xlsx", data_only=True)
    ws = next(w for w in ws if w.title.startswith(title))
    out = {}
    for r in ws.iter_rows(values_only=True):
        r = r[-10:]
        if str(r[0] or "").strip().isdigit():
            out[int(r[0])] = r
    return out


def evidence(p, tables):
    n, grp = p["ref"], p["grp"]
    if n is None:
        return None
    clean = lambda x: re.sub(r"\s+", " ", str(x or "")).strip()
    if grp in "BC":
        r = tables["no"][n]
        return {"source": "심평원 불승인 요법(2026.11.18.)", "no": n, "disease": clean(r.get("암종")), "regimen": clean(r["항암화학요법"]), "result": "불승인", "reason": clean(r.get("불인정사유"))}
    if grp == "D":
        r = tables["ok"][n]
        return {"source": "심평원 인정되고 있는 허가초과 항암요법(2026.11.18.)", "no": n, "disease": clean(r.get("암종")), "regimen": clean(r["항암화학요법"]),
                "target": clean(r.get("투여대상")), "line": clean(r.get("투여단계")), "result": "인정(신청 기관에 한함)"}
    r = tables["g_ok" if grp == "G" else "g_no"][n]
    return {"source": "심평원 허가초과 약제 비급여 사용 " + ("승인" if grp == "G" else "불승인") + " 사례(2026.9.)", "no": n, "year": clean(r[1]), "regimen": clean(r[2]),
            "target": clean(r[4]), "result": clean(r[8]), "reason": clean(r[9])}


def main():
    img = WORK / "images"
    img.mkdir(parents=True, exist_ok=True)
    prev = set()
    for f in ROOT.glob("data/persona_test_122*/cases.json"):
        if f.parent != WORK:
            for c in json.loads(f.read_text(encoding="utf-8")):
                prev.add(c["persona"]["name"])
                prev.add((c["persona"].get("care") or {}).get("name"))
    prods = products()
    tables = {"no": {int(r["연번"]): r for r in sheet_rows("불승인", "연번") if r.get("연번", "").isdigit()},
              "ok": {int(r["요법코드"]): r for r in sheet_rows("인정", "요법코드") if r.get("요법코드", "").isdigit()}, "g_ok": approvals("승인"), "g_no": approvals("불승인")}
    combos = {}
    for r in json.loads((ROOT / "data/processed/approval_1224/regimens.json").read_text(encoding="utf-8")):
        for c in r["combos"]:
            combos.setdefault(tuple(c), set()).add(r["kind"])
    cases, missing = [], set()
    for p in build(prev):
        rng = random.Random(p["id"])
        o = p["care"] or p
        truth = []
        for d in p["drugs"]:
            rx_ = re.compile(ALT.get(d, d))
            c = sorted(x for x in prods if rx_.search(x[1]) and not BAD.search(x[1]))
            if not c:
                missing.add(d)
                continue
            seq, n = rng.choice(c)
            truth.append({"printed_name": n, "truth_item_seq": seq, "ingredient": d, "ingredient_en": ING[d], "dose": "1캡슐" if "캡슐" in n else "1정",
                          "times": rng.choice([1, 2]), "days": rng.choice([14, 21, 28]), "how": rng.choice(["식후 30분", "아침 식후", "저녁 식후"]), "cond": p["cond"][0]})
        dxs = [(p["code"], p["cond"][0])]
        doc = {"id": p["id"], "name": o["name"], "rrn": rrn(o["birth"], o["sex"]), "sex": "남" if o["sex"] == "M" else "여", "age": age_of(o["birth"]),
               "clinic": rng.choice(CLINIC), "pharm": rng.choice(PHARM), "date": p["rx_date"], "dx": dxs, "doctor": "(가상)의사",
               "opinion": [f"상기 환자는 {dxs[0][1]}(으)로 진단함.", "처방한 약을 지시대로 복용할 것."],
               "drugs": [(fit(t["printed_name"]), t["dose"], t["times"], t["days"], t["how"]) for t in truth]}
        docs = {}
        for kind, fn in (("rx", rx), ("bag", bag), ("dx", dx)):
            fn(doc).save(img / f"{p['id']}_{kind}.png")
            docs[kind] = str((img / f"{p['id']}_{kind}.png").relative_to(ROOT))
        key = tuple(sorted({ING[d] for d in p["drugs"]}))
        cases.append({"persona": p, "docs": docs, "truth": truth, "dx": dxs, "evidence": evidence(p, tables), "combo_in_hira": sorted(combos.get(key, [])) if len(key) > 1 else None})
    (WORK / "cases.json").write_text(json.dumps(cases, ensure_ascii=False, indent=1), encoding="utf-8")
    print("사례", len(cases), {k: sum(c["persona"]["grp"] == k for c in cases) for k in GROUPS}, "제품을 못 찾은 성분:", missing or "없음")


if __name__ == "__main__":
    main()
