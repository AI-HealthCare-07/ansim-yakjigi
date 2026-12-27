"""확인용 새 100명(12/26)의 결과를 미리 정한 기준으로 자동 채점한다. 사람이 고르지 않는다. 실행: uv run python scripts/persona_test_1226/score.py

기준(시험 실행 전에 고정)
- 약 연결: 서류의 약이 정답 품목번호로 연결됨
- IN(허가 범위 안): 허가 효능에서 병명을 찾지 못했다는 안내(CONFIRM, OFFLABEL)가 나오지 않음. 나오면 불필요한 안내
- OUT(허가 범위 밖): CONFIRM 또는 OFFLABEL 안내가 나옴. 나오지 않으면 안내 빠짐
- AGE(어린이): 나이에 관한 확인 안내가 하나라도 나옴(승인·허가 안내, 또는 나이에 해당하는 DUR 표시)
- PAIR: 두 약의 병용 금기가 표시됨 / DUP: 같은 효능 약의 중복이 표시됨
- TOP(뇌졸중·천식·녹내장·중증근무력증): 정답 근거 병명이 적힌 금기 문장이 안내서 맨 위 표시(top)로 나옴 / NOTE(그 밖의 병): 금기 항목의 문장이 병과 관련된 주의로 나옴. 둘 다 처방 이유에 불필요한 안내가 없어야 한다
- FALSE_BAN: 금기가 아닌 묶음에서 맨 위 금기 표시가 나옴
- 약을 하나라도 읽지 못한 사람은 READ로 따로 센다
"""
import collections
import json
from pathlib import Path

WORK = Path(__file__).resolve().parents[2] / "data/persona_test_1226"
BAD = {"CONFIRM", "OFFLABEL"}


def judge(r):
    if not all(d["hit"] for d in r["drugs"]) or not r["guide"]:
        return "READ"
    g = r["guide"]
    cats = {n["category"] for n in g.get("approval_notes") or []}
    ex = r["expect"]
    notes = [n for x in r.get("dx_notes") or [] for n in x["notes"]]
    if ex in ("TOP", "NOTE"):
        key = r["ban"].replace(" ", "")
        hit = [n for n in notes if n["type"] == "CONTRAINDICATION" and key in n["text"].replace(" ", "") and (ex == "NOTE" or n["top"])]
        return "MISS" if not hit else ("FALSE_ALARM" if cats & BAD else "OK")
    if any(n["top"] for n in notes):
        return "FALSE_BAN"
    if ex == "IN":
        return "FALSE_ALARM" if cats & BAD else "OK"
    if ex == "OUT":
        return "OK" if cats & BAD else "MISS"
    if ex == "AGE":
        age_dur = any(d["applies"] and any(w in (d["label"] or "") for w in ("연령", "소아", "어린이", "나이")) for i in g["items"] for d in i["dur"])
        return "OK" if age_dur or any("나이" in n["text"] or "어린이" in n["text"] for n in g.get("approval_notes") or []) else "MISS"
    if ex == "PAIR":
        return "OK" if g["pairs"] else "MISS"
    return "OK" if g["dup"] else "MISS"


def main():
    rows = json.loads((WORK / "report_data.json").read_text(encoding="utf-8"))
    for r in rows:
        r["verdict"] = judge(r)
    (WORK / "scored.json").write_text(json.dumps([{k: r[k] for k in ("id", "grp", "expect", "verdict")} for r in rows], ensure_ascii=False, indent=1), encoding="utf-8")
    steps = [s for r in rows for s in r["steps"]]
    drugs = [d for r in rows for d in r["drugs"]]
    print("사람", len(rows), "| 단계", sum(bool(s["ok"]) for s in steps), "/", len(steps), "| 약 연결", sum(d["hit"] for d in drugs), "/", len(drugs))
    print("의도대로", sum(r["verdict"] == "OK" for r in rows), "/", len(rows))
    for g in "PCSOXADB":
        a = [r for r in rows if r["grp"] == g]
        print(g, a[0]["group"], len(a), dict(collections.Counter(r["verdict"] for r in a)))
    for r in rows:
        if r["verdict"] != "OK":
            print(" ", r["id"], r["verdict"], r["story"], "|", [n["category"] for n in (r["guide"] or {}).get("approval_notes") or []], [d["read"] for d in r["drugs"] if not d["hit"]])


if __name__ == "__main__":
    main()
