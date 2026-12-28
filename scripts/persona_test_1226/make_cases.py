"""확인용 새 100명(12/26)의 서류 그림과 정답, 기대 결과를 만든다. 품목은 draw.py가 무작위로 고른 것을 그대로 쓴다."""
import hashlib
import json
import random
import re
import sys
from datetime import date
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
WORK = ROOT / "data/persona_test_1226"
sys.path[:0] = [str(HERE), str(ROOT / "scripts")]
from make_demo_persona import bag, dx, font, rx  # noqa: E402
from personas import GROUPS, build  # noqa: E402

TODAY = date(2026, 12, 26)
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
    for f in ROOT.glob("data/persona_test_122[2-5]*/cases.json"):
        for c in json.loads(f.read_text(encoding="utf-8")):
            prev |= {c["persona"]["name"], (c["persona"].get("care") or {}).get("name")}
            old_codes |= {k[0] for k in c.get("dx") or []}
    kcd = json.loads((WORK / "kcd.json").read_text(encoding="utf-8"))
    item = {r["n"]: r["item"] for r in json.loads((WORK / "draw.json").read_text(encoding="utf-8"))["rows"]}
    nb = json.loads((WORK / "nb.json").read_text(encoding="utf-8"))
    cases, bad = [], []
    for p in build(prev, kcd, item):
        rng, o, truth = random.Random(p["id"]), p["care"] or p, []
        for n_, code, cond, need in zip(p["draws"], p["codes"], p["cond"], p["proof"]):  # noqa: B905 (B 묶음은 병명이 하나 더 많다)
            seq, n, _, _, ee = item[n_]
            if need and p["expect"] != "AGE" and need not in re.sub(r"\s+", " ", ee):
                bad.append((p["id"], code, need))
                continue
            ban = " ".join(b for _, b in nb[str(n_)]["ban"]).replace("&nbsp;", " ")
            if (p["ban"] and p["ban"] not in ban) or (p["expect"] == "AGE" and need not in nb[str(n_)]["nb"].replace("&nbsp;", " ")):
                bad.append((p["id"], code, p["ban"] or need))
                continue
            n = re.sub(r"\s+", "", n)
            truth.append({"printed_name": n, "truth_item_seq": seq, "ingredient": n_, "dose": "1캡슐" if "캡슐" in n else "1정", "times": rng.choice([1, 2]), "days": rng.choice([7, 14, 28]),
                          "how": rng.choice(["식후 30분", "아침 식후", "저녁 식후"]), "cond": cond, "efficacy": ee.strip()[:1500], "proof": need or None})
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
