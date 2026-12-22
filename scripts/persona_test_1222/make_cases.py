"""가상 이용자 50명의 서류 그림(처방전·약봉투·진단서)과 정답(약 품목번호)을 만든다.
약은 개발용 가상 처방 약 목록(data/synthetic/v2/drug_pool.json, 식약처 품목)에서 질환별 분류로 고른다. 평가용 별도 표본(holdout)은 쓰지 않는다.
실행(프로젝트 폴더): uv run python scripts/persona_test_1222/make_cases.py
"""
import json, random, re, sys
from datetime import date
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
WORK = ROOT / "data/persona_test_1222"  # 그림·정답은 git 제외 폴더에 만든다
sys.path[:0] = [str(HERE), str(ROOT / "scripts")]
from personas import COND, P  # noqa: E402
from make_demo_persona import bag, dx, rx  # noqa: E402

TODAY = date(2026, 12, 22)
POOL = json.loads((ROOT / "data/synthetic/v2/drug_pool.json").read_text(encoding="utf-8"))
ORAL = re.compile(r"(정|캡슐|시럽|과립|현탁|액|산)")
INJ = re.compile(r"주(사|\d|$|\(|[0-9])|주\d|주사|주$")
LIQ = re.compile(r"(시럽|현탁액|내용액)")
# 약 목록에 어린이 시럽이 없어, 8세 미만은 시연 자료에서 쓴 시럽 이름을 그대로 쓴다(정답 품목번호 없음, 이름 연결만 확인)
KID_SYRUP = [("부루펜시럽(이부프로펜)", "5mL"), ("코푸시럽", "4mL")]
POOL = [d for d in POOL if ORAL.search(d["item_name"]) and not INJ.search(d["item_name"]) and "외용" not in d["item_name"]]
CLINIC = ["(가상)새봄내과의원", "(가상)한빛가정의학과의원", "(가상)바른정형외과의원", "(가상)푸른숲내과의원", "(가상)해맑은소아청소년과의원",
          "(가상)늘봄신경과의원", "(가상)맑은비뇨의학과의원", "(가상)우리여성의원", "(가상)햇빛정신건강의학과의원", "(가상)튼튼이비인후과의원"]
PHARM = ["(가상)햇살약국", "(가상)초록약국", "(가상)바른약국", "(가상)온누리약국", "(가상)하나약국"]
TIMING = ["식후 30분", "아침 식후", "저녁 식후", "취침 전", "아침·저녁 식후"]


def age_of(birth):
    b = date.fromisoformat(birth)
    return TODAY.year - b.year - ((TODAY.month, TODAY.day) < (b.month, b.day))


def rrn(birth, sex):
    b = date.fromisoformat(birth)
    g = ("1" if sex == "M" else "2") if b.year < 2000 else ("3" if sex == "M" else "4")
    return f"{b:%y%m%d}-{g}******"


def pick_drugs(rng, conds, child):
    out, used = [], set()
    for c in conds:
        for cls in COND[c][2]:
            cands = [d for d in POOL if d["class_name"] == cls and d["item_seq"] not in used]
            if child:
                liq = [d for d in cands if LIQ.search(d["item_name"])]
                cands = liq or cands
            if not cands:
                continue
            d = rng.choice(cands)
            used.add(d["item_seq"])
            liquid = bool(LIQ.search(d["item_name"]))
            unit = ("5mL" if liquid else ("1캡슐" if "캡슐" in d["item_name"] else "1정"))
            tm = rng.choice([1, 2, 3]) if not child else 3
            days = rng.choice([3, 5, 7]) if c in ("감기", "기침", "장염", "방광염", "구토", "생리통", "요통") else rng.choice([14, 28, 30, 60, 90])
            how = TIMING[0] if tm == 3 else (TIMING[4] if tm == 2 else rng.choice(TIMING[1:4]))
            out.append({"printed_name": d["item_name"], "truth_item_seq": d["item_seq"], "class_name": cls,
                        "dose": unit, "times": tm, "days": days, "how": how, "cond": c})
    return out


def doc_person(pid, name, birth, sex, conds, rng):
    a = age_of(birth)
    if a < 8:
        drugs = [{"printed_name": n, "truth_item_seq": None, "class_name": "", "dose": u, "times": 3, "days": 3,
                  "how": "식후 30분", "cond": conds[0]} for n, u in KID_SYRUP]
    else:
        drugs = pick_drugs(rng, conds, a < 14)
    dxs = [(COND[c][0], COND[c][1]) for c in conds]
    return {"id": pid, "name": name, "rrn": rrn(birth, sex), "sex": "남" if sex == "M" else "여", "age": a,
            "clinic": rng.choice(CLINIC), "pharm": rng.choice(PHARM), "date": "2026-12-21", "dx": dxs, "doctor": "(가상)의사",
            "opinion": [f"상기 환자는 {', '.join(n for _, n in dxs)}(으)로 진단함." if dxs else "상기 환자를 진료함.", "처방한 약을 지시대로 복용할 것."],
            "drugs": [(d["printed_name"], d["dose"], d["times"], d["days"], d["how"]) for d in drugs], "_truth": drugs}


def main():
    WORK.mkdir(parents=True, exist_ok=True)
    img = WORK / "images"
    img.mkdir(exist_ok=True)
    cases = []
    for p in P:
        rng = random.Random(p["id"])
        owner = p["care"] or p
        conds = owner["cond"] if p["care"] else p["cond"]
        case = {"persona": p, "docs": {}}
        if conds:
            d = doc_person(p["id"], owner["name"], owner["birth"], owner["sex"], conds, rng)
            for kind, fn in (("rx", rx), ("bag", bag), ("dx", dx)):
                fn(d).save(img / f"{p['id']}_{kind}.png")
                case["docs"][kind] = str(img / f"{p['id']}_{kind}.png")
            case["truth"] = d["_truth"]
            case["dx"] = d["dx"]
            if "upload_other" in p["flow"]:  # 같은 집 다른 사람(아내)의 처방전
                o = doc_person(p["id"] + "o", "홍정숙", "1955-09-09", "F", ["고혈압"], rng)
                rx(o).save(img / f"{p['id']}_other_rx.png")
                case["docs"]["other"] = str(img / f"{p['id']}_other_rx.png")
        cases.append(case)
        print(p["id"], owner["name"], [t["printed_name"] for t in case.get("truth", [])])
    (WORK / "cases.json").write_text(json.dumps(cases, ensure_ascii=False, indent=1), encoding="utf-8")
    print("cases.json", len(cases))


if __name__ == "__main__":
    main()
