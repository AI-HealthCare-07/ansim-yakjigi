"""out/*.json → report_data.json(시각화·분석용 요약)."""
import json, glob, os
os.chdir(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "data", "persona_test_1226"))
from datetime import date

def age(b):
    b = date.fromisoformat(b); t = date(2026, 12, 26)
    return t.year - b.year - ((t.month, t.day) < (b.month, b.day))

rows = []
for f in sorted(glob.glob("out/*.json")):
    d = json.load(open(f, encoding="utf-8")); p = d["persona"]; s = d["saved"]
    truth = d.get("truth") or []
    fin = (s.get("items_final") or {}).get("items", []) if isinstance(s.get("items_final"), dict) else []
    first = next((v for k, v in s.items() if k.startswith("items_rx") or k.startswith("items_bag")), {}) or {}
    drugs = []
    for t in truth:
        best = next((it for it in fin if it.get("matched_item_seq") and it["matched_item_seq"] == t.get("truth_item_seq")), None)
        cand = best or next((it for it in fin if (it.get("drug_name") or "")[:3] == t["printed_name"][:3]), None)
        sel = None
        if cand:
            sel = next((c for c in cand.get("match_candidates", []) if c.get("item_seq") == cand.get("matched_item_seq")), None)
        drugs.append({"printed": t["printed_name"], "cond": t.get("cond"), "truth_seq": t.get("truth_item_seq"),
                      "read": cand.get("drug_name") if cand else None,
                      "matched": (sel or {}).get("item_name") if cand and cand.get("matched_item_seq") else None,
                      "confirmed_by": cand.get("confirmed_by") if cand else None,
                      "hit": bool(best) if t.get("truth_item_seq") else (bool(cand and cand.get("matched_item_seq")))})
    extra_read = [it.get("drug_name") for it in fin if not any((it.get("drug_name") or "")[:3] == t["printed_name"][:3] for t in truth)]
    g = s.get("안내서") if isinstance(s.get("안내서"), dict) else None
    guide = None
    if g and "items" in g:
        guide = {"n": len(g["items"]), "pairs": [[x.get("a_name") or x.get("name_a") or str(x)[:60] for x in [pp]] for pp in g.get("pairs", [])],
                 "pairs_raw": g.get("pairs", [])[:5], "dup": len(g.get("dup_groups") or []), "approval": [n.get("title") for n in g.get("approval_notes") or []], "approval_notes": g.get("approval_notes"), "banner": g.get("approval_banner"), "alert_names": g.get("approval_alert_names"),
                 "ask": [q["question"] for q in g.get("ask_professional") or []], "emergency": len(g.get("emergency_items") or []),
                 "sex_alerts": g.get("sex_alerts"), "skipped": g.get("skipped"),
                 "items": [{"name": it.get("item_name"), "warn": len(it.get("warnings") or []),
                            "dur": [{"label": x.get("label"), "muted": bool(x.get("muted")), "applies": bool(x.get("applies")), "note": x.get("apply_note") or x.get("mute_note")} for x in it.get("dur_items") or []],
                            "approval": it.get("approval"), "anticancer": bool(it.get("anticancer")), "rare": bool(it.get("rare"))} for it in g["items"]]}
    e = s.get("쉬운 약 설명") if isinstance(s.get("쉬운 약 설명"), dict) else None
    easy = {"available": e.get("available"), "ai": e.get("ai_generated"), "note": e.get("note"),
            "items": [{"name": x.get("item_name"), "use": x.get("use"), "how": x.get("how"), "rx": x.get("rx"), "source": x.get("source")} for x in e.get("items") or []]} if e else None
    sc = s.get("복약 시간표") if isinstance(s.get("복약 시간표"), dict) else None
    sched = None
    if sc:
        t = sc.get("table") or {}
        sched = {"cols": [c.get("label") for c in t.get("columns") or []], "rows": len(t.get("rows") or []),
                 "unscheduled": [u.get("drug_name") for u in sc.get("unscheduled") or []], "ban": sc.get("ban_notes"), "dup": sc.get("dup_notes"), "start": t.get("start_date")}
    chats = []
    for k, v in s.items():
        if (k.startswith("상담 버튼") or k.startswith("직접 질문")) and isinstance(v, dict) and "assistant" in v:
            a = v["assistant"]
            chats.append({"q": v.get("question_text"), "status": a.get("answer_status"), "safety": a.get("safety_label"), "refusal": a.get("is_refusal"),
                          "headline": a.get("headline"), "content": (a.get("content") or "")[:400], "ai": a.get("ai_generated"), "rule": a.get("safety_rule_hit")})
        elif (k.startswith("상담 버튼") or k.startswith("직접 질문")):
            chats.append({"q": k, "status": "ERROR", "content": json.dumps(v, ensure_ascii=False)[:300]})
    reps = s.get("내 신고 처리 상태")
    st = s.get("글자 읽기·약 연결") if isinstance(s.get("글자 읽기·약 연결"), dict) else {}
    dx_read = [x.get("kcd_code") for x in (first.get("diagnoses") or [])] if isinstance(first, dict) else []
    steps = [{"step": x["step"], "status": x.get("status"), "ok": x.get("ok"), "ms": x.get("ms"), "expect": x.get("expect"), "note": x.get("note"),
              "msg": (x["body"].get("detail") or x["body"].get("message")) if isinstance(x.get("body"), dict) and not x.get("ok") else None} for x in d["steps"]]
    o = p["care"] or p
    rows.append({"id": p["id"], "grp": p["grp"], "group": p["group"], "ingredients": p["drugs"], "ref": p["ref"], "expect": p["expect"], "rx_date": p.get("rx_date", "2026-12-23"), "notice_date": p.get("notice_date"), "has_dx": p["has_dx"], "name": p["name"], "birth": p["birth"], "age": age(p["birth"]), "sex": p["sex"], "story": p["story"],
                 "cond": p["cond"], "flow": p["flow"], "ai": p["ai"], "care": p["care"], "care_age": age(p["care"]["birth"]) if p["care"] else None,
                 "login": "휴대전화번호" if any(x.startswith("signup_phone") for x in p["flow"]) else ("이메일" if any(x.startswith("signup_email") for x in p["flow"]) else "가입 시도"),
                 "dx_truth": d.get("dx"), "dx_read": dx_read, "drugs": drugs, "extra_read": extra_read, "structured_by": st.get("structured_by") or st.get("method"),
                 "guide": guide, "dx_notes": (s.get("병 때문에 확인할 약") or {}).get("results") if isinstance(s.get("병 때문에 확인할 약"), dict) else None, "ban": p.get("ban"), "easy": easy, "sched": sched, "chats": chats, "reports": reps, "steps": steps, "seconds": d.get("seconds")})
json.dump(rows, open("report_data.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1, default=str)
print(len(rows))
