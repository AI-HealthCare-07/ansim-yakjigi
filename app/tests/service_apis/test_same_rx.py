from app.services.same_rx import is_rx_drug, same_prescription


def test_처방전과_약봉투가_같은날이면_같은_처방():
    a = {"doc_type": "PRESCRIPTION", "visit_date": "2026-12-10"}
    b = {"doc_type": "MED_BAG", "visit_date": "2026-12-10"}
    assert same_prescription(a, b) == "SAME"


def test_처방일이_7일_이내면_같은_처방_8일이면_다른_처방():
    a = {"doc_type": "PRESCRIPTION", "visit_date": "2026-12-10"}
    assert same_prescription(a, {"doc_type": "MED_BAG", "visit_date": "2026-12-17"}) == "SAME"
    assert same_prescription(a, {"doc_type": "MED_BAG", "visit_date": "2026-12-18"}) == "DIFFERENT"


def test_처방일이_없으면_판정하지_않는다():
    a = {"doc_type": "PRESCRIPTION", "visit_date": "2026-12-10"}
    assert same_prescription(a, {"doc_type": "MED_BAG", "visit_date": None}) == "UNKNOWN"
    assert same_prescription({"doc_type": "PRESCRIPTION"}, a) == "UNKNOWN"


def test_진료기록_진단서는_같은_처방_판단_대상이_아니다():
    a = {"doc_type": "PRESCRIPTION", "visit_date": "2026-12-10"}
    assert same_prescription(a, {"doc_type": "MEDICAL_RECORD_PDF", "visit_date": "2026-12-10"}) == "UNKNOWN"
    assert same_prescription(a, {"doc_type": "OTHER", "visit_date": "2026-12-10"}) == "UNKNOWN"


def test_문자열_날짜와_date_객체를_같이_다룬다():
    from datetime import date
    a = {"doc_type": "PRESCRIPTION", "visit_date": date(2026, 12, 10)}
    assert same_prescription(a, {"doc_type": "MED_BAG", "visit_date": "2026-12-11"}) == "SAME"
    assert same_prescription(a, {"doc_type": "MED_BAG", "visit_date": "엉터리"}) == "UNKNOWN"


def test_전문의약품만_같은_처방_제외_대상():
    assert is_rx_drug("전문의약품") and is_rx_drug("전문")
    assert not is_rx_drug("일반의약품") and not is_rx_drug("") and not is_rx_drug(None)
