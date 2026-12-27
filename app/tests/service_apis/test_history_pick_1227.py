"""진료내역 PDF에서 지금 드시는 약과 병명을 고르기(12/27). 전부 안내하면 끝난 약으로 금기·중복 안내가 나온다."""
from datetime import date
from pathlib import Path

from app.services.history_pick import apply_pick, build_pick
from app.services.pdf_table import extract_records, is_history, looks_like_history, parse_prescription_pdf
from app.services.schedule_builder import build_table

FIX = Path(__file__).resolve().parents[1] / "fixtures" / "hira_pdf"
TODAY = date(2026, 12, 27)


def _p(name):
    return parse_prescription_pdf((FIX / name).read_bytes())


def test_only_medicines_with_days_left_are_checked():
    pick = build_pick(_p("PB-0161.pdf"), TODAY)
    on = {(g["date"], d["name"]) for g in pick["rx"] for d in g["drugs"] if d["active"]}
    assert on == {("2026-10-29", "렉사프로정10mg"), ("2026-10-05", "자누비아정100mg"), ("2026-10-05", "다이아벡스정500mg")}
    assert [g["date"] for g in pick["rx"]] == sorted((g["date"] for g in pick["rx"]), reverse=True)


def test_last_day_is_included():
    p = {"rows": [{"date": "2026-12-21", "clinic": "a", "name": "약", "total_days": 7}], "visits": []}
    assert build_pick(p, TODAY) is None  # 12/21부터 7일 = 12/27까지. 한 번의 처방이면 고를 것이 없다
    assert build_pick(p, date(2026, 12, 28))["rx"][0]["drugs"][0]["active"] is False


def test_only_picked_rows_are_kept():
    p = _p("PB-1627.pdf")
    ids = {(g["date"], d["name"]): d["id"] for g in build_pick(p, TODAY)["rx"] for d in g["drugs"]}
    r = apply_pick(p, [ids[("2026-10-25", "아모잘탄정5/50mg")], ids[("2026-10-18", "리피토정10mg")], ids[("2026-02-02", "리피토정10mg")]], [], TODAY)
    assert [(d["name"], d["date"], d["total_days"]) for d in r["drugs"]] == [("아모잘탄정5/50mg", "2026-10-25", 90), ("리피토정10mg", "2026-10-18", None)]
    assert r["visit_date"] == "2026-10-25" and r["diagnoses"] == []
    assert apply_pick(p, [9999], [], TODAY) is None and apply_pick(p, [-1], [], TODAY) is None


def test_visits_are_listed_so_illness_can_be_matched_to_the_medicine():
    p = {"rows": [], "visits": [{"date": "2026-12-20", "clinic": "가의원", "kcd_code": "J00", "name": "감기"}, {"date": "2024-01-05", "kcd_code": "I63.9", "name": "뇌경색증"},
                                {"date": "2024-02-05", "kcd_code": "I63.9", "name": "뇌경색증"}]}
    dx = {d["kcd_code"]: d for d in build_pick(p, TODAY)["dx"]}
    assert dx["J00"]["visits"] == [{"date": "2026-12-20", "clinic": "가의원"}] and not dx["J00"]["serious"]
    assert dx["I63.9"]["serious"] and len(dx["I63.9"]["visits"]) == 2
    r = apply_pick(p, [], [dx["I63.9"]["id"]], TODAY)
    assert [d["kcd_code"] for d in r["diagnoses"]] == ["I63.9"] and len(r["visits"]) == 2


def test_schedule_counts_each_medicine_from_its_own_date():
    it = {"times_per_day": 2, "dose_per_time": 1, "dose_unit": "정", "timing_text": None}
    t = build_table([dict(it, item_id=1, drug_name="가", total_days=90, dispensed_date="2026-10-05"),
                     dict(it, item_id=2, drug_name="나", total_days=7, dispensed_date=date(2026, 12, 24))], "2026-12-24")
    last = {i: max(r["date_to"] for r in t["rows"] if any(c["item_id"] == i for cs in r["cells"].values() for c in cs)) for i in (1, 2)}
    assert last == {1: "2027-01-02", 2: "2026-12-30"}


def test_history_is_recognized_whatever_type_was_chosen():
    """실제 심평원 PDF를 '처방전'으로 올리면 사진처럼 읽어 순번이 먹는 양이 되던 문제."""
    for f in FIX.glob("*.pdf"):
        assert is_history(*extract_records(f.read_bytes())), f.name
    assert not is_history([{"name": "가정", "date": ""}, {"name": "나정"}], [])


def test_history_table_read_as_a_picture_is_not_used():
    assert looks_like_history(["1", "페니라민정(클로르페", "니라민말레산염)_(", "2mg/1정)", "아디팜정(히드록시진", "염산염)_(10mg/1정)", "베실산염)_(10mg/1정"])
    assert not looks_like_history(["페니라민정(클로르페니라민말레산염) 1정 3회 5일", "아디팜정10mg", "user_name (가상)"])


def test_pharmacy_line_of_the_same_medicine_is_not_listed_twice():
    r = [{"date": "2026-12-20", "clinic": c, "name": n, "total_days": 3} for c, n in (("가의원", "약1"), ("나약국", "약1"), ("나약국", "약2"))]
    rx = build_pick({"rows": r, "visits": []}, TODAY)["rx"]
    assert sorted((g["clinic"], d["name"]) for g in rx for d in g["drugs"]) == [("가의원", "약1"), ("나약국", "약2")]
