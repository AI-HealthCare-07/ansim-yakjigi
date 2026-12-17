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


def test_이름표_다음_줄이_칸_이름이면_그다음_줄_이름을_가린다():
    out = _m(["환자성명", "질병분류기호", "박정숙", "C34"])
    assert out[1] == "질병분류기호" and out[2] == "[이름]" and out[3] == "C34"


def test_잘못_읽은_이름표와_다른_줄에_또_나온_의사_이름():
    out = _m(["처명의사", "문대법", "교부일", "처방의사 문태성(인)", "[의료기관] 의사 서도윤 (면허번호 12345)"])
    assert "문대법" not in " ".join(out) and "문태성" not in " ".join(out) and "서도윤" not in " ".join(out)


def test_처방의약품_표_머리는_의사로_가리지_않는다():
    assert _m(["처방의약품의명칭/1회투약량/1일투여횟수/총투약일수/용법"])[0].startswith("처방의약품")


def test_회원_이름은_이름표를_잘못_읽어도_가린다():
    out = mask_lines(["성행 송예은 (예/10세)", "송 예은"], known_names=["송예은"])[0]
    assert "송예은" not in "".join(out).replace(" ", "")
