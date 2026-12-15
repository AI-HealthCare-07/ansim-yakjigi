"""병원·의원·의사 이름 가리기(12/16 보강). AI로 보내는 글자와 저장하는 글자에 의료기관·의사 이름이 남지 않게 한다."""
from app.services.pii_mask import mask_lines


def _m(lines):
    return mask_lines(lines)[0]


def test_의원이_붙지_않은_진료과_의원_이름을_가린다():
    out = _m(["튼튼내과", "행복정형외과", "맑은이비인후과의원", "밝은안과", "하나피부과"])
    assert out == ["[의료기관]"] * 5


def test_센터_재단_대학_이름을_가린다():
    out = _m(["국립암센터", "서울메디컬센터", "강남세브란스", "가톨릭대학교 서울성모병원", "○○의료재단"])
    assert all("[의료기관]" in x for x in out)
    assert not any(w in " ".join(out) for w in ("암센터", "세브란스", "가톨릭", "재단"))


def test_칸_이름이_짧은_병원과_원장_교수를_가린다():
    out = _m(["병원: 우리들", "정신건강의학과 김원장", "홍길동 교수"])
    assert "우리들" not in out[0] and out[1].endswith("[의사]") and out[2] == "[의사]"


def test_약_이름_병명_진료과_칸은_그대로_둔다():
    keep = ["진료과: 내과", "타그리소정80밀리그램", "노바스크정5mg 1정 1일1회 30일", "본태성(일차성)고혈압",
            "기타 외과적 처치 후 상태", "안과용 점안액", "내과적 질환"]
    assert _m(keep) == keep
