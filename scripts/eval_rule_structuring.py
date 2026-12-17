"""규칙 구조화(rule_structuring) 정확도를 개발용 가상 처방(v2)으로 잰다. 테스트용 v2_test·holdout은 쓰지 않는다.

처방을 그림으로 그림 → OCR → 개인정보 가림 → 규칙 구조화 → 정답과 칸별 비교.
--ai 를 주면 같은 글자를 기존 AI 구조화(structure_ocr)에도 보내 비교한다(ANTHROPIC_API_KEY 필요, Mac에서 실행).
사용: python scripts/eval_rule_structuring.py [N=100] [시작=0] [--ai]
"""
import asyncio, difflib, json, logging, os, sys, tempfile
sys.path[:0] = [os.path.dirname(__file__), os.path.dirname(os.path.dirname(os.path.abspath(__file__)))]
logging.disable(logging.CRITICAL)
from make_demo_prescription import load_records, render
from app.services.ocr import run_ocr
from app.services.pii_mask import mask_lines, mask_org_neighbors
from app.services.rule_structuring import structure_rules

FIELDS = ("name", "dose_per_time", "times_per_day", "total_days", "timing")


def sim(a, b):
    return difflib.SequenceMatcher(None, (a or "").replace(" ", ""), (b or "").replace(" ", "")).ratio()


def score(doc, rec, tot):
    tot["docs"] += 1
    tot["date"] += str(doc.visit_date or "") == (rec.get("visit_date") or "")
    gold_dx = {d["kcd_code"] for d in rec.get("diagnoses") or [] if d.get("kcd_code")}
    got_dx = {d.kcd_code for d in doc.diagnoses if d.kcd_code}
    tot["dx_gold"] += len(gold_dx); tot["dx_hit"] += len(gold_dx & got_dx); tot["dx_extra"] += len(got_dx - gold_dx)
    tot["extra_drugs"] += max(0, len(doc.drugs) - len(rec["drugs"]))
    for g in rec["drugs"]:
        tot["drugs"] += 1
        best = max(doc.drugs, key=lambda d: sim(d.name, g["printed_name"]), default=None)
        if best is None or sim(best.name, g["printed_name"]) < 0.85:
            continue
        tot["name"] += 1
        tot["dose_per_time"] += best.dose_per_time is not None and float(best.dose_per_time) == float(g["dose_per_time"])
        tot["times_per_day"] += best.times_per_day == g["times_per_day"]
        tot["total_days"] += best.total_days == g["total_days"]
        tot["timing"] += (best.timing or "").replace(" ", "") == (g.get("timing") or "").replace(" ", "")
        tot["all4"] += (best.dose_per_time is not None and float(best.dose_per_time) == float(g["dose_per_time"])
                        and best.times_per_day == g["times_per_day"] and best.total_days == g["total_days"])


def report(name, t):
    d, n = t["docs"] or 1, t["drugs"] or 1
    pct = lambda x, y: f"{100 * x / y:.1f}%"
    return {"방식": name, "처방 수": t["docs"], "약 수": t["drugs"], "약 이름": pct(t["name"], n),
            "1회량": pct(t["dose_per_time"], n), "횟수": pct(t["times_per_day"], n), "일수": pct(t["total_days"], n),
            "세 칸 모두": pct(t["all4"], n), "복용 시점": pct(t["timing"], n), "진료일": pct(t["date"], d),
            "상병코드": pct(t["dx_hit"], t["dx_gold"] or 1), "잘못 더 읽은 약": t["extra_drugs"], "잘못 더 읽은 상병": t["dx_extra"]}


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    N = int(args[0]) if args else 100
    start = int(args[1]) if len(args) > 1 else 0
    use_ai = "--ai" in sys.argv
    new = lambda: dict.fromkeys(["docs", "date", "dx_gold", "dx_hit", "dx_extra", "drugs", "extra_drugs", "all4", *FIELDS], 0)
    rule_t, ai_t, fails = new(), new(), []
    tmp = tempfile.mkdtemp()
    if use_ai:
        from app.services.structuring import structure_ocr
    for i, rec in enumerate(load_records()[start:start + N]):
        p = os.path.join(tmp, "r.png"); render(rec, p)
        lines, c = mask_lines(run_ocr(p).lines); lines, c = mask_org_neighbors(lines, c)
        doc = structure_rules(lines)
        before = rule_t["all4"]; score(doc, rec, rule_t)
        if rule_t["all4"] - before < len(rec["drugs"]) and len(fails) < 5:
            fails.append({"id": rec["record_id"], "lines": lines, "got": json.loads(doc.model_dump_json(exclude_none=True))["drugs"]})
        if use_ai:
            try:
                ad, _ = asyncio.run(structure_ocr(lines)); score(ad, rec, ai_t)
            except Exception as e:  # noqa: BLE001
                ai_t["docs"] += 1; ai_t["drugs"] += len(rec["drugs"]); print("AI 실패", rec["record_id"], type(e).__name__)
    out = [report("규칙(서버 안)", rule_t)] + ([report("AI(Claude)", ai_t)] if use_ai else [])
    print(json.dumps(out, ensure_ascii=False, indent=1))
    if "--fails" in sys.argv:
        print(json.dumps(fails, ensure_ascii=False, indent=0))


if __name__ == "__main__":
    main()
