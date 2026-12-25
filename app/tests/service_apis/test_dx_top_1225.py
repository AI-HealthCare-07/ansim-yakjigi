"""병 때문에 먹으면 안 된다고 허가 문서에 적힌 약(12/25, 확인용 시험 V080)."""
from app.services.dx_notes import keywords_for, top_ban

STROKE = {"kcd_code": "I63.5", "name": "대뇌동맥의 상세불명 폐쇄 또는 협착에 의한 뇌경색증"}
ASTHMA = {"kcd_code": "J45.9", "name": "상세불명의 천식"}


def test_stroke_history_contraindication_is_found():
    s = "3) 뇌졸중 또는 일과성 허혈 발작(TIA)에 대한 병력이 있는 환자"
    assert "뇌졸중" in keywords_for(STROKE)
    assert top_ban(STROKE, "CONTRAINDICATION", s)
    assert not top_ban(STROKE, "CAUTION", s)
    assert not top_ban({"kcd_code": "I10", "name": "고혈압"}, "CONTRAINDICATION", s)


def test_asthma_drug_wording_is_not_a_ban():
    assert top_ban(ASTHMA, "CONTRAINDICATION", "기관지 천식 또는 그 병력이 있는 환자")
    assert not top_ban(ASTHMA, "CONTRAINDICATION", "천식 지속상태 또는 급성 천식발작의 1차 치료가 필요한 환자")


def test_diabetic_coma_does_not_alarm_every_diabetic():
    assert not top_ban({"kcd_code": "E11.2", "name": "2형 당뇨병"}, "CONTRAINDICATION", "중증 케톤산증, 당뇨병성 혼수 환자")
