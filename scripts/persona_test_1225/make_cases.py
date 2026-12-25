"""가상 이용자 100명(12/25)의 서류 그림과 정답, 기대 결과를 만든다. 실행: uv run python scripts/persona_test_1225/make_cases.py
약은 식약처 허가 품목에서 고르고, 허가 범위 안(IN)으로 정한 사람은 고른 품목의 허가 효능에 NEED의 문구가 있는지 확인한다."""
import hashlib
import json
import random
import re
import sys
from datetime import date
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
WORK = ROOT / "data/persona_test_1225"
sys.path[:0] = [str(HERE), str(ROOT / "scripts")]
from make_demo_persona import bag, dx, font, rx  # noqa: E402
from personas import GROUPS, build  # noqa: E402

TODAY = date(2026, 12, 25)
ALT = {"포도씨": "엔테론", "리튬": "탄산리튬|리단", "티옥트산": "티옥트산|치옥트산", "글레카프레비르·피브렌타스비르": "마비렛", "트리플루리딘·티피라실": "론서프", "알렌드론산": "알렌드론|포사맥스",
       "부스피론": "부스피론|부스파", "발프로산": "발프로|데파코트", "라록시펜": "라록시펜|랄록시펜", "히드록시카르바미드": "히드록시카르바미드|하이드린", "플루벤다졸": "플루벤다졸|젤콤",
       "보리코나졸": "보리코나졸|브이펜드", "엽산": "엽산|폴산", "에스시탈로프람": "에스시탈로프람|에스씨탈로프람"}
# 허가 효능 원문에서 확인한 문구. 이 문구가 없는 품목은 고르지 않는다
NEED = {"I47.1": "상실성빈맥|상심실성", "I87.2": "정맥림프", "B35.1": "발톱진균", "B37.3": "질칸디다", "B00.9": "단순포진", "B02.9": "대상포진", "B18.1": "만성 B형", "E05.0": "갑상선기능항진", "E22.1": "고프로락틴혈증",
        "E87.6": "저칼륨혈증", "D52.9": "폴산결핍|엽산결핍", "M10.0": "통풍", "F31.9": "조울증", "F10.2": "알코올 의존", "F17.2": "금연", "G50.0": "삼차신경통", "G25.8": "하지 ?불안", "G70.0": "근무력증", "H81.0": "메니에르",
        "H40.1": "녹내장", "I26.9": "폐색전증", "I70.2": "동맥경화|동맥폐색", "K86.1": "만성 ?췌장염", "L20.9": "아토피", "L03.9": "피부조직 감염", "M45": "척추염", "N97.0": "배란", "N80.9": "자궁내막증", "M32.9": "루푸스",
        "B51.9": "말라리아", "A59.0": "트리코모나스", "M79.7": "섬유근육통", "F52.4": "조루", "I95.1": "기립", "E66.9": "비만", "A53.9": "매독", "J11.1": "인플루엔자", "I50.0": "울혈성 ?심부전", "G81.1": "경직성 마비",
        "G43.0": "편두통", "M81.0": "골다공증", "F41.1": "불안", "K58.0": "설사형|설사를", "B80": "요충", "F95.2": "투렛|뚜렛", "F98.0": "유뇨증", "G40.3": "10세 ?이상 소아", "J02.0": "인후두염|인두염", "G40.2": "부분 뇌전증",
        "Q85.0": "신경섬유종", "T75.3": "멀미", "G12.1": "척수성 근위축", "C88.0": "발덴스트롬", "C83.1": "외투세포", "C20": "직장암", "C34.3": "비소세포폐암", "E27.1": "애디슨|부신피질", "G10": "헌팅", "Q61.2": "다낭신",
        "N25.8": "부갑상선", "B44.9": "Aspergillus|아스페르길루스", "A30.9": "한센병|나병", "E78.1": "트리글리세라이드", "L40.9": "성인", "E11.5": "성인", "F51.0": "성인", "B36.0": "어루러기", "E78.2": "혼합형|고지혈증", "R52.0": "급성통증", "M19.9": "골관절염", "A16.9": "결핵",
        "B18.2": "C형 ?간염", "K21.9": "역류", "K26.9": "십이지장궤양"}
BAD = re.compile(r"수출|외용|겔|크림|연고|점안|질정|질캡슐|시럽|구강붕해|주사|/|복합|듀오|플러스|,")
MULTI = {"글레카프레비르·피브렌타스비르", "트리플루리딘·티피라실"}
CLINIC = ["(가상)가온종합병원", "(가상)은하대학교병원", "(가상)참좋은내과의원", "(가상)솔빛의원", "(가상)한울병원"]
PHARM = ["(가상)새솔약국", "(가상)다정약국", "(가상)큰빛약국", "(가상)나래약국"]


def age_of(b):
    b = date.fromisoformat(b)
    return TODAY.year - b.year - ((TODAY.month, TODAY.day) < (b.month, b.day))


def rrn(birth, sex):
    b = date.fromisoformat(birth)
    return f"{b:%y%m%d}-{('1' if sex == 'M' else '2') if b.year < 2000 else ('3' if sex == 'M' else '4')}******"


def fit(name):
    """서류 그림의 약 이름 칸(약 470px)을 넘으면 괄호 안 성분명을 빼고 적는다."""
    return name if font(30).getlength(name) <= 470 else name.split("(")[0].strip()


def main():
    img = WORK / "images"
    img.mkdir(parents=True, exist_ok=True)
    prev, old_codes = set(), set()
    for f in ROOT.glob("data/persona_test_122[2-4]*/cases.json"):
        for c in json.loads(f.read_text(encoding="utf-8")):
            prev |= {c["persona"]["name"], (c["persona"].get("care") or {}).get("name")}
            old_codes |= {k[0] for k in c.get("dx") or []}
    kcd = json.loads((WORK / "kcd.json").read_text(encoding="utf-8"))
    prods = [json.loads(x) for x in open(WORK / "oral_index.jsonl", encoding="utf-8")]
    cases, bad = [], []
    for p in build(prev, kcd):
        rng, o, truth = random.Random(p["id"]), p["care"] or p, []
        for d, code, cond in zip(p["drugs"], p["codes"], p["cond"], strict=True):
            rx_, need = re.compile(ALT.get(d, d)), NEED.get(code) if p["expect"] != "OUT" else None
            c = sorted((x for x in prods if rx_.search(x[1] + " " + re.sub(r"\[M\d+\]", "", x[3] or "")) and not BAD.search(x[1]) and (d in MULTI or (x[3] or "").count("[M") <= 1) and (not need or re.search(need, x[4]))), key=lambda x: x[0])
            if not c:
                bad.append((p["id"], code, d))
                continue
            seq, n, _, _, ee = rng.choice(c)
            n = re.sub(r"\s+", "", n) if "\n" in n else n
            truth.append({"printed_name": n, "truth_item_seq": seq, "ingredient": d, "dose": "1캡슐" if "캡슐" in n else "1정", "times": rng.choice([1, 2]), "days": rng.choice([7, 14, 28]),
                          "how": rng.choice(["식후 30분", "아침 식후", "저녁 식후"]), "cond": cond, "efficacy": ee.strip()[:1500], "proof": re.search(need, ee)[0] if need else None})
        if len(truth) != len(p["drugs"]):
            continue
        dxs = list(zip(p["codes"], p["cond"], strict=True))
        doc = {"id": p["id"], "name": o["name"], "rrn": rrn(o["birth"], o["sex"]), "sex": "남" if o["sex"] == "M" else "여", "age": age_of(o["birth"]), "clinic": rng.choice(CLINIC), "pharm": rng.choice(PHARM), "date": p["rx_date"],
               "dx": dxs, "doctor": "(가상)의사", "opinion": [f"상기 환자는 {dxs[0][1]}(으)로 진단함.", "처방한 약을 지시대로 복용할 것."],
               "drugs": [(fit(t["printed_name"]), t["dose"], t["times"], t["days"], t["how"]) for t in truth]}
        docs = {}
        for kind, fn in (("rx", rx), ("bag", bag), ("dx", dx)):
            fn(doc).save(img / f"{p['id']}_{kind}.png")
            docs[kind] = str((img / f"{p['id']}_{kind}.png").relative_to(ROOT))
        cases.append({"persona": p, "docs": docs, "truth": truth, "dx": dxs, "evidence": None, "combo_in_hira": None})
    if bad:
        sys.exit(f"약을 고르지 못함: {bad}")
    text = json.dumps(cases, ensure_ascii=False, indent=1)
    (WORK / "cases.json").write_text(text, encoding="utf-8")
    print("사례", len(cases), {k: sum(c["persona"]["grp"] == k for c in cases) for k in GROUPS}, "앞선 시험과 겹친 질병코드:", sorted({k for c in cases for k in c["persona"]["codes"]} & old_codes) or "없음")
    print("기대 결과 고정(SHA-256):", hashlib.sha256(text.encode()).hexdigest()[:16])


if __name__ == "__main__":
    main()
