"""AI 없는 쉬운 약 설명의 정해 둔 문장(12/25)."""
from app.services.easy_rules import easy_caution, easy_how, easy_symptoms, easy_use


def test_쓰임은_병_이름을_쉬운_말로_짧게():
    assert easy_use("1. 본태성 고혈압 2. 만성 심부전") == "고혈압, 심부전(심장 기능이 약해진 병)에 쓰는 약입니다."
    assert easy_use("제2형 당뇨병 환자의 혈당조절을 향상시키기 위해 식사요법 및 운동요법의 보조제로 투여한다.") == "제2형 당뇨병에 쓰는 약입니다."
    assert easy_use("") is None


def test_환자_조건이나_균_이름은_쓰임으로_쓰지_않는다():
    t = easy_use("다음 환자에서는 기존 치료제에 반응하지 않는 경우에 한하여 사용한다. 심혈관계 고위험군 환자. 류마티스 관절염")
    assert t == "류마티스 관절염에 쓰는 약입니다."
    assert "독감" not in easy_use("○ 유효균종 인플루엔자균, 대장균 ○ 적응증 편도염, 방광염")


def test_여러_용법이_적혀_있으면_횟수를_쓰지_않는다():
    assert easy_how("성인은 1일 1회 1정 식후 복용한다.") == "보통 밥 먹은 뒤에 하루 1번 먹습니다."
    assert easy_how("고혈압: 1일 1회. 협심증: 1일 2회.") is None


def test_주의는_두_문장까지이고_근거_원문이_있다():
    t, src = easy_caution(["1) 중증의 간장애 환자", "2) 중증의 신장애 환자", "졸음이 올 수 있으므로 자동차 운전을 하지 않는다."])
    assert t.count("세요.") <= 2 and "운전" in t and len(src) == 2
    t, src = easy_caution(["이 약은 운전 및 기계 조작 능력에 영향을 미치지 않는다."])
    assert "운전" not in t and src == []


def test_다른_약_때문인_저혈당은_이_약의_주의로_쓰지_않는다():
    assert "혈당" not in easy_caution(["당뇨약 투여 환자에서 이 약 투여 시작 후 저혈당증 사례가 보고되었다."])[0]


def test_부작용은_증상_이름만_쉬운_말로():
    assert easy_symptoms(["소화기계: 때때로 구역, 설사, 복통"]) == "속이 울렁거림, 설사, 배 아픔"
    assert easy_symptoms(["선택된 이상반응에 대한 설명"]) is None


def test_고지혈증_약은_예방하는_병보다_먼저_적는다():
    t = easy_use("1. 심혈관 질환 위험성 감소: 심근경색, 뇌졸중 2. 고지혈증: 원발성 고콜레스테롤혈증")
    assert t.startswith("고지혈증") and "뇌졸중" not in t
