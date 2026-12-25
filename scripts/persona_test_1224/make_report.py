"""report_data.json → 시각화 HTML(이용 내역 전체). 실행: uv run python scripts/persona_test_1224/make_report.py"""
import base64
import collections
import io
import json
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
WORK = ROOT / "data/persona_test_1224"
OUT = ROOT / "docs/가상이용자_100명_허가밖_시험_결과_2026-12-24.html"
# 안내서의 승인 안내를 설계 의도와 견준 평가(코드별 설명은 EV)
SPECIAL = {"T002": "miss", "T066": "miss", "T007": "miss", "T008": "miss", "T005": "name", "T031": "name", "T043": "name", "T044": "name", "T068": "name",
           "T027": "read", "T097": "read", "T026": "stage", **{k: "combo" for k in "T032 T039 T041 T046 T049 T067 T070 T073".split()}}
# 재시험(수정 뒤) 평가
SPECIAL2 = {"T026": "stage", "T027": "read", "T097": "read", "T082": "age", "T098": "age"}
EV = {"ok": "의도대로 안내", "miss": "승인 확인 안내 없음", "combo": "병용 조합 미반영", "name": "병명 표기 차이", "stage": "치료 단계 미구분", "age": "나이 조건 미대조", "read": "약 이름 못 읽음"}


def evaluate(r):
    if r["id"] in SPECIAL:
        return SPECIAL[r["id"]]
    return "miss" if r["grp"] in "GH" and not (r["guide"] or {}).get("approval_notes") else "ok"


def evaluate2(r):
    """재시험 평가. 항암제·일반약의 안내가 빠지면 miss로 되돌린다."""
    if r["id"] in SPECIAL2:
        return SPECIAL2[r["id"]]
    return "miss" if r["grp"] in "BCDEFGH" and not (r["guide"] or {}).get("approval_notes") else "ok"


def main():
    rows = json.loads((WORK / "report_data.json").read_text(encoding="utf-8"))
    first = {r["id"]: r for r in json.loads((WORK / "report_data_round1.json").read_text(encoding="utf-8"))}
    cases = {c["persona"]["id"]: c for c in json.loads((WORK / "cases.json").read_text(encoding="utf-8"))}
    thumbs = {}
    for r in rows:
        c = cases[r["id"]]
        r.update(ev=evaluate2(r), ev1=evaluate(first[r["id"]]), n1=[n["title"] for n in (first[r["id"]]["guide"] or {}).get("approval_notes") or []], evidence=c["evidence"], combo=c["combo_in_hira"], rx_date=c["persona"]["rx_date"], notice_date=c["persona"]["notice_date"], doc=[])
        for k, cap in (("bag" if "upload_bag" in r["flow"] else "rx", "약봉투" if "upload_bag" in r["flow"] else "처방전"),) + ((("dx", "진단서"),) if r["has_dx"] else ()):
            im = Image.open(WORK / f"images/{r['id']}_{k}.png").convert("RGB")
            im.thumbnail((620, 620))
            b = io.BytesIO()
            im.save(b, "JPEG", quality=60)
            thumbs[f"{r['id']}_{k}"] = base64.b64encode(b.getvalue()).decode()
            r["doc"].append([k, cap])
        if r["guide"]:
            r["guide"].pop("pairs", None)
    (WORK / "evaluated.json").write_text(json.dumps([{k: r[k] for k in ("id", "grp", "ev1", "ev")} for r in rows]), encoding="utf-8")
    html = (Path(__file__).parent / "report_template.html").read_text(encoding="utf-8")
    dump = lambda x: json.dumps(x, ensure_ascii=False).replace("</", "<\\/")
    OUT.write_text(html.replace("/*DATA*/", f"const DATA={dump(rows)},TH={dump(thumbs)},EV={dump(EV)};"), encoding="utf-8")
    print(OUT.name, OUT.stat().st_size, dict(collections.Counter(r["ev"] for r in rows)))
    for g in "ABCDEFGH":
        print(g, dict(collections.Counter(r["ev"] for r in rows if r["grp"] == g)))


if __name__ == "__main__":
    main()
