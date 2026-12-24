"""12/23 중증·희귀질환 시험(R 50명)에서 진단서의 질병분류 공식 병명이 허가 효능 문구와 표현이 달라 '병명을 찾지 못했어요'가 나온 경우."""
from app.services.dx_match import core_terms, efficacy_sentences


def _hit(kcd_name: str, ee: str) -> bool:
    return bool(efficacy_sentences(ee, core_terms({"kcd_name": kcd_name})))


def test_official_cancer_names_match_efficacy_terms():
    assert _hit("만성 골수성 백혈병, BCR/ABL-양성", "필라델피아 염색체 양성 만성 골수성 백혈병 환자의 치료")
    assert _hit("상세불명의 기관지 또는 폐의 악성 신생물", "EGFR 변이 양성인 국소 진행성 또는 전이성 비소세포폐암")
    assert _hit("간세포암종", "절제 불가능한 간세포암 환자의 1차 치료")
    assert _hit("신우를 제외한 신장의 악성 신생물", "진행성 신세포암")
    assert _hit("B-세포형 만성 림프구성 백혈병", "만성 림프구성 백혈병 환자의 치료")


def test_official_rare_disease_names_match_efficacy_terms():
    assert _hit("특발성 혈소판감소성 자색반", "만성 면역성 혈소판감소증 성인 환자")
    assert _hit("기타 스핑고지질증", "1형 고셔병 성인 환자")
    assert _hit("상세불명의 인체면역결핍바이러스병", "HIV-1 감염 성인 환자의 치료")
    assert _hit("뇌하수체-의존성 쿠싱병", "수술이 적합하지 않은 쿠싱병 성인 환자")


def test_unrelated_name_still_not_found():
    assert not _hit("상세불명의 류마티스관절염", "만성 면역성 혈소판감소증 성인 환자")
