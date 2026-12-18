from app.services.easy_words import validate_guide
from app.services.unit_guard import unit_mismatch

SYNTHROID = "성인 : 레보치록신나트륨으로서 보통 1일 1회 25-400㎍ 경구투여한다. 유지량은 100-400㎍ 이다."


def test_microgram_to_milligram_is_caught():  # 12/18 새벽 씬지로이드 오류
    assert unit_mismatch("보통 1일 1회 25~400 mg 먹습니다.", SYNTHROID)


def test_same_unit_other_spelling_passes():
    assert unit_mismatch("하루 한 번 25~400 μg을 먹어요.", SYNTHROID) == []
    assert unit_mismatch("하루 한 번 25~400mcg을 먹어요.", SYNTHROID) == []
    assert unit_mismatch("유지량은 100~400마이크로그램이에요.", SYNTHROID) == []
    assert unit_mismatch("1회 5mL씩 먹어요.", "1회 5㎖씩 복용") == []


def test_unit_conversion_is_caught():
    assert unit_mismatch("1회 500밀리그램", "1회 0.5g")
    assert unit_mismatch("1회 5g", "1회 5mg")
    assert unit_mismatch("1회 10 mL", "1회 10 L")


def test_new_korean_unit_without_number_is_caught():
    assert unit_mismatch("정해진 밀리그램만 드세요.", "1회 1정 복용")


def test_text_without_units_passes():
    assert unit_mismatch("하루 세 번 식후에 드세요.", "1일 3회 식후 복용") == []


def test_guide_drops_drug_with_unit_change():
    drugs = [{"n": 1, "name": "씬지로이드정", "efficacy": "갑상선기능저하증", "usage": SYNTHROID, "caution": ""}]
    bad = '[{"n":1,"what":"갑상선기능저하증에 써요.","how":"하루 한 번 25~400 mg 드세요.","caution":"x"}]'
    assert validate_guide(bad, drugs) == {}
