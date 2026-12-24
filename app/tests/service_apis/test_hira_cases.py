"""심평원 자료 대조(12/24). 자료 파일 app/data/hira_approval.json이 있어야 한다."""
from app.services import hira_cases as h
from app.services.chat_safety import route_topic
from app.services.dx_match import core_terms, efficacy_sentences


def _by(ing):
    return next(s for s, v in h._data()["seq_ingr"].items() if v == [ing])


def _it(ing, anti=True):
    return {"item_seq": _by(ing), "item_name": ing, "anticancer": anti}


def test_같은_암종의_불승인_병용을_찾는다():
    r = h.regimen_cases([_it("everolimus"), _it("tamoxifen")], ["C50.9"], "2026-12-23")
    assert r["kinds"] == ["NO"] and r["cases"][0]["no"] == "226"


def test_공고_시행일보다_앞선_처방():
    its = [_it("ibrutinib"), _it("venetoclax")]
    c = next(c for c in h.regimen_cases(its, ["C91.1"], "2025-05-12")["cases"] if c["kind"] == "NOTICE")
    assert c["effective"] == "2025-06-05" and c["before_notice"] is True
    c = next(c for c in h.regimen_cases(its, ["C91.1"], "2025-07-01")["cases"] if c["kind"] == "NOTICE")
    assert c["before_notice"] is False


def test_다른_암종이면_사례를_붙이지_않는다():
    r = h.regimen_cases([_it("everolimus"), _it("tamoxifen")], ["C34.9"])
    assert r["cases"] == [] and r["other"] is True


def test_항암제가_없으면_견주지_않는다():
    assert h.regimen_cases([_it("metformin", False)], ["C50.9"]) is None


def test_분류_코드가_없는_항암제():
    assert h.is_anticancer_seq("202600226")  # 오티닙정40밀리그램(오시머티닙)


def test_일반약_사례는_병명이_맞을_때만():
    assert [c["kind"] for c in h.general_cases(_by("quetiapine"), ["불면증"])] == ["NO"]
    assert h.general_cases(_by("quetiapine"), ["고혈압"]) == []


def test_표기만_다른_병명():
    for dx, ee in (("다발골수종", "2. 새로 진단된 다발성골수종환자 치료"), ("간세포암종", "절제불가능한 간세포성암 환자의 1차 치료"), ("상세불명의 만성 콩팥병", "만성 신장병 환자"),
                   ("합병증을 동반하지 않은 2형 당뇨병", "제2형 당뇨병 환자의 치료")):
        assert efficacy_sentences(ee, core_terms({"name": dx})), dx
    assert not efficacy_sentences("양극성장애의 우울삽화의 급성 치료", core_terms({"name": "상세불명의 우울에피소드"}))


def test_승인_질문과_부작용_질문():
    assert route_topic("심평원 승인은 어디서 확인하나요?") == "SUP-APPROVAL"
    assert route_topic("이 약이 제 병에 허가된 약인가요?") == "SUP-APPROVAL"
    assert route_topic("허가 안 된 병에 써서 부작용이 생기면 어떻게 하나요?") == "GEN-SIDEEFF"
    assert route_topic("이 약은 무슨 병에 쓰는 약인가요?") == "GEN-EFFICACY"
