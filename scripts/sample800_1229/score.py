"""평가용 별도 표본 800건을 미리 정한 기준으로 자동 채점하고 결과 문서를 만든다. 사람이 고르지 않는다.

기준(실행 전에 고정)
- 약 연결 정답: 정답 품목번호로 연결됨, 또는 이름이 완전히 같은 품목으로 연결됨
- 다른 품목 연결: 연결됐지만 정답이 아님. 성분 다름, 함량 다름(이름의 숫자가 다름), 성분·함량 같음(회사만 다름)으로 나눔. 자동으로 확정된 것(AUTO)을 따로 셈
- 연결 안 됨: 후보만 보여 주거나 못 읽어 이용자가 확인해야 함
- 1회량·횟수·일수: 맞음 / 비어 있음(이용자가 채움) / 틀리게 읽음. 이름으로 짝지은 약만 셈(짝: 같은 순서가 아니라 이름이 가장 비슷한 것, 비슷한 정도 0.6 이상)
- 위험 오류: 성분이나 함량이 다른 약으로 자동 확정, 또는 1회량·횟수를 틀리게 읽음
- 중증 300건(항암제·먹는 면역억제제): 약이 정답 품목으로 연결되고 안내서가 만들어진 것만 판정하고, 나머지는 '읽지 못해 판정 제외'로 셈
  IN(허가 효능에 병명 있음): CONFIRM·OFFLABEL 안내가 없으면 맞음, 있으면 불필요한 안내
  OUT(허가 효능에 병명 없음): CONFIRM·OFFLABEL 안내가 있으면 맞음, 없으면 안내 빠짐
  NODX(병명이 적힌 서류 없음): CONFIRM_NODX 안내가 있으면 맞음
- 병명 기호: 처방전에서 적힌 기호를 읽은 비율
- 신뢰구간: 윌슨 95%"""
import csv
import difflib
import html
import json
import math
import re
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PILOT = "--pilot" in sys.argv
WORK = ROOT / ("data/sample800_1229_pilot2" if PILOT else "data/sample800_1229")
DOC = WORK if PILOT else ROOT / "docs"
nz = lambda s: re.sub(r"\s+", "", s or "")  # noqa: E731
codes = lambda s: tuple(sorted(set(re.findall(r"M\d+", s or "")))) or nz(s)  # noqa: E731

nums = lambda s: re.findall(r"\d+(?:\.\d+)?", nz(s).split("(")[0])  # noqa: E731  이름에 적힌 함량 숫자


def ci(k, n):
    if not n:
        return "-"
    p, z = k / n, 1.96
    c, h = (p + z * z / 2 / n) / (1 + z * z / n), z * math.sqrt(p * (1 - p) / n + z * z / 4 / n / n) / (1 + z * z / n)
    return f"{100 * max(0, c - h):.1f}~{100 * min(1, c + h):.1f}%"


def judge(case, res, idx):
    items = ((res["saved"].get("items") or {}).get("items")) or []
    rows, left = [], list(items)
    for t in case["drugs"]:
        sim = lambda x: max(difflib.SequenceMatcher(None, nz(x.get("drug_name")), nz(n)).ratio() for n in (t["printed"], t["name"]))  # noqa: B023,E731
        b = max(left, key=sim, default=None)
        r = {"id": case["id"], "kind": case["kind"], "truth": t["printed"], "read": None, "link": "읽지 못함", "auto": False, "dose": "빈칸", "times": "빈칸", "days": "빈칸"}
        if b is not None and sim(b) >= 0.6:
            left.remove(b)
            seq, r["read"], r["auto"] = b.get("matched_item_seq"), b.get("drug_name"), b.get("confirmed_by") == "AUTO"
            name, ingr = idx.get(seq, (None, None))
            if not seq:
                r["link"] = "연결 안 됨"
            elif seq == t["seq"] or nz(name) == nz(t["name"]):
                r["link"] = "정답"
            else:
                r["link"] = "다른 품목(성분 다름)" if codes(ingr) != codes(t["ingr"]) else "다른 품목(성분·함량 같음)" if nums(name) == nums(t["name"]) else "다른 품목(함량 다름)"
                r["linked"] = name or seq
            for k, col, g in (("dose", "dose_per_time", t["dose"]), ("times", "times_per_day", t["times"]), ("days", "total_days", t["days"])):
                v = b.get(col)
                r[k] = "빈칸" if v is None else "맞음" if float(v) == float(g) else "틀림"
                if r[k] == "틀림":
                    r[k + "_read"] = f"{v} (정답 {g})"
        rows.append(r)
    got = {(d.get("kcd_code") or "").replace(".", "") for d in ((res["saved"].get("items") or {}).get("diagnoses")) or []} | {
        (d.get("kcd_code") or "").replace(".", "") for d in ((res["saved"].get("read") or {}).get("structured") or {}).get("diagnoses") or []}
    return rows, sum(k.replace(".", "") in got for k in case["dx"]), len(left)


def main():
    cases = json.loads((WORK / "cases.json").read_text(encoding="utf-8"))
    idx = {p[0]: (p[1], p[3]) for p in map(json.loads, open(ROOT / "data/persona_test_1225/oral_index.jsonl", encoding="utf-8"))}
    R, dxh, dxn, extra, steps, owner, guide, sch, ms = [], 0, 0, 0, [], Counter(), 0, 0, []
    for c in cases:
        res = json.loads((WORK / "out" / f"{c['id']}.json").read_text(encoding="utf-8"))
        a, h, e = judge(c, res, idx)
        R += a
        dxh, dxn, extra = dxh + h, dxn + len(c["dx"]), extra + e
        steps += [{**s, "id": c["id"]} for s in res["steps"]]
        owner[res["saved"].get("owner")] += 1
        guide, sch = guide + bool(res["saved"].get("guide")), sch + bool(res["saved"].get("schedule"))
        ms.append(sum(s["ms"] for s in res["steps"] if s["step"] in ("서류 올리기", "글자 읽기·약 연결")))
    n, frozen = len(cases), (WORK / "frozen_before_run.txt").read_text(encoding="utf-8").splitlines()
    danger = [r for r in R if (r["link"] in ("다른 품목(성분 다름)", "다른 품목(함량 다름)") and r["auto"]) or "틀림" in (r["dose"], r["times"])]
    sv = {k: Counter() for k in ("IN", "OUT", "NODX")}
    miss = []
    byid = {}
    for r in R:
        byid.setdefault(r["id"], r)
    for c in cases:
        if not c.get("severe"):
            continue
        s, r = json.loads((WORK / "out" / f"{c['id']}.json").read_text(encoding="utf-8"))["saved"], byid[c["id"]]
        if r["link"] != "정답" or not s.get("guide"):
            sv[c["severe"]]["제외"] += 1
            continue
        cat = {x["category"] for x in s.get("notes") or []}
        ok = {"IN": not cat & {"CONFIRM", "OFFLABEL"}, "OUT": bool(cat & {"CONFIRM", "OFFLABEL"}), "NODX": "CONFIRM_NODX" in cat}[c["severe"]]
        sv[c["severe"]]["맞음" if ok else "틀림"] += 1
        if not ok:
            miss.append(f"{c['id']} · {c['drugs'][0]['printed']} · {', '.join(c['dx']) or '병명 없음'} · {({'IN': '불필요한 안내', 'OUT': '확인 안내 빠짐', 'NODX': '병명 확인 안내 빠짐'})[c['severe']]}")
    T = []

    def row(name, k, m, note=""):
        T.append((name, f"{k:,} / {m:,}", f"{100 * k / m:.1f}%" if m else "-", ci(k, m), note))
    link = Counter(r["link"] for r in R)
    row("약 연결 정답", link["정답"], len(R), "정답 품목 또는 이름이 완전히 같은 품목")
    for kd, nm in (("rx", "처방전"), ("bag", "약봉투")):
        a = [r for r in R if r["kind"] == kd]
        row(f"　{nm}", sum(r["link"] == "정답" for r in a), len(a))
    for k in ("연결 안 됨", "읽지 못함", "다른 품목(성분·함량 같음)", "다른 품목(함량 다름)", "다른 품목(성분 다름)"):
        row(k, link[k], len(R), {"연결 안 됨": "이용자가 확인", "읽지 못함": "이용자가 직접 추가"}.get(k, "이 가운데 자동 확정 %d개" % sum(r["auto"] for r in R if r["link"] == k)))
    m = [r for r in R if r["read"]]
    for k, nm in (("dose", "1회량"), ("times", "하루 횟수"), ("days", "총 일수")):
        w = Counter(r[k] for r in m)
        row(f"{nm} 맞음", w["맞음"], len(m), f"빈칸 {w['빈칸']}개, 틀리게 읽음 {w['틀림']}개")
    row("병명 기호 읽음", dxh, dxn, f"처방전 {sum(c['kind'] == 'rx' for c in cases)}장")
    row("본인 서류로 확인", n - owner["DIFFERENT"] - owner[None], n, f"다른 사람으로 잘못 막음 {owner['DIFFERENT']}건")
    row("안내서 만들기", guide, n)
    row("시간표 만들기", sch, n)
    row("오류 없이 끝난 단계", sum(s["ok"] for s in steps), len(steps))
    for k, nm, note in (("IN", "중증: 허가 효능에 병명 있음 → 불필요한 안내 없음", ""), ("OUT", "중증: 허가 효능에 병명 없음 → 병원 확인 안내", "안내가 빠지면 틀림"), ("NODX", "중증: 병명 서류 없음 → 병명·승인 확인 안내", "")):
        row(nm, sv[k]["맞음"], sv[k]["맞음"] + sv[k]["틀림"], (note + ". " if note else "") + f"읽지 못해 판정 제외 {sv[k]['제외']}건")
    row("위험 오류가 있는 약", len(danger), len(R), "성분이나 함량이 다른 약으로 자동 확정, 또는 1회량·횟수를 틀리게 읽음")
    ms.sort()
    head = [f"표본: 가상 이용자 {n}명의 서류 {n}장(처방전 {sum(c['kind'] == 'rx' for c in cases)}, 약봉투 {sum(c['kind'] == 'bag' for c in cases)}), 약 {len(R):,}개. 실제 인물과 서류가 아니다.",
            "약은 식약처 허가 품목에서 무작위로 골랐다. 개발용 자료와 앞선 가상 이용자 시험에 쓴 품목은 뺐다.",
            f"이 가운데 {sum(bool(c.get('severe')) for c in cases)}건은 항암제와 먹는 면역억제제를 쓰는 중증환자다. 허가 효능에 병명이 있는 경우, 없는 경우, 병명 서류가 없는 경우를 같은 수로 넣었다.",
            f"코드와 정답, 채점 기준을 실행 직전에 고정했다({frozen[0]}, {frozen[1][:10]}, {frozen[2]}).",
            "로컬 서버에서 인공지능을 쓰지 않는 설정으로 한 번 실행했다. 첫 결과이며, 결과를 보고 고쳐 다시 재지 않았다.",
            f"서류 한 장을 올리고 약을 연결하는 데 걸린 시간: 가운데 값 {ms[n // 2] / 1000:.1f}초, 95% {ms[int(n * .95)] / 1000:.1f}초(두 명씩 동시에 실행)."]
    lim = ["서류 그림이 깨끗한 인쇄체라 실제 사진보다 읽기 쉽다. 휴대폰으로 찍은 사진의 정확도는 이 시험으로 알 수 없다.",
           "약 이름이 서류 칸보다 긴 품목은 표본에서 뺐다. 약 조합과 병명은 무작위라 실제 처방과 다르다.",
           "중증 정답은 병명 표와 식약처 허가 효능 글을 낱말로 견주어 정했다. 치료 단계, 유전자 검사, 병용 조건까지 맞는지는 재지 않았고, 의사나 약사가 확인한 정답이 아니다.",
           "서비스는 승인 여부를 판정하지 않는다. 확인하라는 안내가 나와야 할 때 나오는지만 쟀다.",
           "12/18에 정한 쉬운 약 설명의 오류 기준(위험 오류 0건, 오류 1% 미만)은 이 시험으로 증명되지 않는다."]
    ex = sorted(danger, key=lambda r: r["id"])[:30]
    exl = [f"{r['id']} · {r['truth']} → " + (f"{r.get('linked')}(으)로 연결" if r["link"].startswith("다른") and r["auto"] else ", ".join(f"{a} {r[b + '_read']}" for a, b in (("1회량", "dose"), ("횟수", "times")) if r[b] == "틀림")) for r in ex]
    failed = Counter((s["step"], s["status"]) for s in steps if not s["ok"])
    md = ["# 평가용 별도 표본 800건 시험 결과(2026-12-29)", "", *[f"- {x}" for x in head], "", "## 결과", "", "| 항목 | 개수 | 비율 | 95% 신뢰구간 | 비고 |", "| --- | --- | --- | --- | --- |", *["| " + " | ".join(r) + " |" for r in T], "",
          f"서류에 없는 약을 더 읽은 것: {extra}개", "", "## 위험 오류 목록" + (f"(전체 {len(danger)}개 가운데 {len(ex)}개)" if len(danger) > len(ex) else ""), "", *([f"- {x}" for x in exl] or ["- 없음"]), "",
          "## 중증 안내가 틀린 사례" + (f"({len(miss)}건 가운데 40건)" if len(miss) > 40 else f"({len(miss)}건)"), "", *([f"- {x}" for x in miss[:40]] or ["- 없음"]), "", "## 실패한 단계", "", *([f"- {k[0]}({k[1]}): {v}건" for k, v in failed.most_common()] or ["- 없음"]), "", "## 한계", "", *[f"- {x}" for x in lim], ""]
    (DOC / "평가용표본_800건_시험결과_2026-12-29.md").write_text("\n".join(md), encoding="utf-8")
    bar = lambda r: f'<tr><td>{html.escape(r[0])}</td><td class=n>{r[1]}</td><td><div class=t><i style="width:{r[2] if r[2] != "-" else "0%"}"></i></div></td><td class=n><b>{r[2]}</b></td><td class=n>{r[3]}</td><td>{html.escape(r[4])}</td></tr>'  # noqa: E731
    li = lambda L: "<ul>" + "".join(f"<li>{html.escape(x)}</li>" for x in L) + "</ul>"  # noqa: E731
    (DOC / "평가용표본_800건_시험결과_2026-12-29.html").write_text(f'''<!doctype html><html lang=ko><meta charset=utf-8><meta name=viewport content="width=device-width"><title>평가용 별도 표본 800건 시험 결과</title><style>body{{font:16px/1.65 "Apple SD Gothic Neo","Noto Sans CJK KR","Malgun Gothic",sans-serif;color:#16302b;max-width:1060px;margin:32px auto;padding:0 20px;word-break:keep-all}}h1{{font-size:28px;margin:0 0 12px}}h2{{font-size:20px;margin:32px 0 8px}}table{{border-collapse:collapse;width:100%;font-size:15px}}td,th{{border-bottom:1px solid #d5ddd8;padding:9px 8px;text-align:left;vertical-align:top}}.n{{white-space:nowrap;text-align:right}}.t{{width:180px;height:12px;background:#e8eeea;margin-top:7px}}.t i{{display:block;height:12px;background:#1d7f68}}</style><h1>평가용 별도 표본 800건 시험 결과</h1>{li(head)}<h2>결과</h2><div style="overflow-x:auto"><table><tr><th>항목<th class=n>개수<th><th class=n>비율<th class=n>95% 신뢰구간<th>비고</tr>{"".join(map(bar, T))}</table></div><h2>위험 오류 {len(danger)}개{" 가운데 " + str(len(ex)) + "개" if len(danger) > len(ex) else ""}</h2>{li(exl or ["없음"])}<h2>중증 안내가 틀린 사례 {len(miss)}건</h2>{li(miss[:40] or ["없음"])}<h2>한계</h2>{li(lim)}</html>''', encoding="utf-8")
    keys = ["id", "kind", "truth", "read", "link", "linked", "auto", "dose", "times", "days", "dose_read", "times_read", "days_read"]
    with open(DOC / "평가용표본_800건_약별채점_2026-12-29.csv", "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, keys, extrasaction="ignore")
        w.writeheader()
        w.writerows(R)
    print("\n".join(" | ".join(r[:4]) for r in T))
    print("끝났어요. 결과:", DOC / "평가용표본_800건_시험결과_2026-12-29.md")


if __name__ == "__main__":
    main()
