"""AI 없이 규칙으로 처방 항목을 읽는다(AI 사용에 동의하지 않은 이용자용)."""
from app.services.rule_structuring import structure_rules

ONE_LINE = ["처방전", "진료일:2026-05-14", "상병:[110.9]본태성 고혈압", "처방 의약품의 명칭 1회량 횟수 일수",
            "자이그라정50밀리그램(실데나필시트르산염)", "0.5정 하루 1회 30일 아침 식후 30분",
            "장듀오캡슐", "1캡슐 하루 2회 7일 식후 30분"]
COLUMNS = ["처방전", "환자 성명 [이름]", "처방일 2026-12-01 (가상)[의료기관]", "약이름", "1회량", "횟수", "일수",
           "노바스크정5mg", "1정", "1일1회", "30일", "쎄레브렉스캡슐200mg", "1캡슐", "1일1회", "10일", "복용법:아침 식후30분"]


def test_한_줄에_적힌_용법을_읽는다():
    d = structure_rules(ONE_LINE)
    assert str(d.visit_date) == "2026-05-14"
    a, b = d.drugs
    assert (a.dose_per_time, a.dose_unit, a.times_per_day, a.total_days, a.timing) == (0.5, "정", 1, 30, "아침 식후 30분")
    assert (b.dose_per_time, b.dose_unit, b.times_per_day, b.total_days) == (1.0, "캡슐", 2, 7)
    assert [x.kcd_code for x in d.diagnoses] == ["I10.9"]  # OCR이 I를 1로 읽은 것을 고친다
    assert d.unclear == []


def test_칸마다_줄이_나뉜_표를_읽는다():
    d = structure_rules(COLUMNS)
    assert [x.name for x in d.drugs] == ["노바스크정5mg", "쎄레브렉스캡슐200mg"]
    assert all(x.times_per_day == 1 for x in d.drugs) and [x.total_days for x in d.drugs] == [30, 10]
    assert d.drugs[0].timing == "아침 식후30분"


def test_약을_못_찾으면_직접_입력을_안내한다():
    d = structure_rules(["진단서", "상병:[K29.1]급성 위염"])
    assert d.drugs == [] and "직접 입력" in d.unclear[0] and d.diagnoses[0].kcd_code == "K29.1"


def test_빠진_칸은_확인_필요로_남긴다():
    d = structure_rules(["타이레놀정500밀리그램", "1정"])
    assert d.drugs[0].times_per_day is None and "횟수" in d.unclear[0]
