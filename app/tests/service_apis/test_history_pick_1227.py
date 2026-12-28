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


def test_usage_that_cannot_be_stored_is_left_empty():
    """연고의 1회 투약량이 0이나 0.004로 적힌 처방내역에서 '서비스 점검 중'으로 멈추던 문제(12/28)."""
    from app.services.matching import fit_usage
    f = lambda **k: fit_usage({"dose_per_time": 1.0, "times_per_day": 1, "total_days": 5, **k})  # noqa: E731
    assert f() == {"dose_per_time": 1.0, "times_per_day": 1, "total_days": 5}
    for v in (0, 0.0, 0.004, 0.225, 10000, None):
        assert f(dose_per_time=v)["dose_per_time"] is None, v
    assert [f(dose_per_time=v)["dose_per_time"] for v in (0.5, 0.33, 0.333, 1.5, 30)] == [0.5, 0.33, 0.333, 1.5, 30]
    assert f(times_per_day=13)["times_per_day"] is None and f(total_days=400)["total_days"] is None


def test_diagnosis_header_names_by_institution():
    """병명 칸의 머리글은 기관마다 다르다(12/28)."""
    from app.services.pdf_table import _col_map
    for name, code in (("주상병명", "주상병코드"), ("상병명", "상병코드"), ("진단명", "질병분류기호"), ("질병명", "질병코드")):
        assert _col_map(["진료일자", "의료기관", code, name]) == {0: "date", 1: "clinic", 2: "kcd", 3: "dz_name"}


def _table_pdf(rows):
    import pymupdf
    doc = pymupdf.open()
    pg, w = doc.new_page(width=842, height=595), 780 / len(rows[0])
    for i, row in enumerate(rows):
        for k, c in enumerate(row):
            box = pymupdf.Rect(30 + k * w, 60 + i * 26, 30 + (k + 1) * w, 86 + i * 26)
            pg.draw_rect(box)
            pg.insert_text((box.x0 + 4, box.y0 + 17), c, fontname="korea", fontsize=9)
    return doc.tobytes()


def test_hira_history_without_drugs_is_not_read_as_drugs():
    """심평원 기본·세부 진료내역에는 상병도 약 이름도 없을 수 있다(12/28). 진료 행위를 약으로 읽지 않는다."""
    import pytest

    from app.services.pdf_table import HistoryWithoutDrugs, UnsupportedPdf
    basic = [["순번", "진료시작일", "병·의원&약국", "진료형태", "내원일수"], ["1", "2026-11-11", "가상내과의원", "외래", "1"]]
    detail = [["순번", "진료시작일", "병·의원&약국", "진료내역", "코드명", "1회투약량", "투약일수"], ["1", "2026-11-11", "가상내과의원", "진찰료", "재진진찰료", "1", "1"]]
    for rows in (basic, detail):
        with pytest.raises(HistoryWithoutDrugs):
            extract_records(_table_pdf(rows))
    with pytest.raises(UnsupportedPdf) as e:  # 처방전 표는 전과 같이 글자 읽기로 넘긴다
        extract_records(_table_pdf([["처방 의약품의 명칭", "1회투약량", "1일투여횟수", "투약일수"], ["가상정", "1", "3", "5"]]))
    assert not isinstance(e.value, HistoryWithoutDrugs)


def test_one_header_never_means_two_columns():
    """머리글 한 칸이 두 뜻으로 읽히면 칸이 합쳐진 표로 잘못 보고 병명 코드를 놓친다(12/28, PyMuPDF 2.2에서 확인)."""
    from app.services.pdf_table import HEADERS, _merged_header
    assert not any(_merged_header([name]) for name in HEADERS)
