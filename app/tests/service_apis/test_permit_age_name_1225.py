"""12/25 새 가상 이용자 100명 시험에서 고친 네 가지: 병명 대조, 약 이름 읽기, 허가 문서의 병용 금기, 어린이 나이 안내."""

from app.services import age_check
from app.services.chat_builder import answer_pairs
from app.services.dx_match import core_terms, efficacy_sentences
from app.services.guide_builder import is_adjunct
from app.services.name_near import Catalog
from app.services.permit_pairs import find_pairs, ingredient_names
from app.services.pii_mask import mask_org_neighbors
from app.services.rule_structuring import structure_rules


def _nb(*arts):
    return "<DOC><SECTION>" + "".join(
        f'<ARTICLE title="{t}">' + "".join(f"<PARAGRAPH>{p}</PARAGRAPH>" for p in ps) + "</ARTICLE>" for t, ps in arts
    ) + "</SECTION></DOC>"


def _row(seq, ingr, nb=""):
    return {"item_seq": seq, "main_item_ingr": ingr, "nb": nb}


def test_병명_코드로_허가_효능의_표현을_찾는다():
    terms = core_terms({"kcd_code": "I10", "name": "본태성(일차성) 고혈압"})
    assert efficacy_sentences("고혈압", terms)
    assert not efficacy_sentences("폐동맥고혈압 환자의 운동능력 개선", terms)


def test_허가_문서에만_있는_병용_금기를_찾는다():
    nb = _nb(("2. 다음 환자에는 투여하지 말 것", ["3) 강력한 CYP3A 유도제[리팜핀, 카바마제핀 등]와의 병용"]))
    got = find_pairs([_row("1", "[M1]글레카프레비르수화물", nb), _row("2", "[M2]리팜피신")])
    assert len(got) == 1 and got[0]["source"] == "PERMIT" and got[0]["cond"] is False
    assert find_pairs([_row("1", "[M1]글레카프레비르수화물", nb), _row("2", "[M2]리팜피신")], {frozenset(("1", "2"))}) == []


def test_금기가_아닌_문장은_병용_금기로_보지_않는다():
    apo = _nb(("5. 상호작용", ["아포모르핀과 병용 투여해서는 안 된다."]))
    assert find_pairs([_row("1", "[M1]온단세트론염산염", apo), _row("2", "[M2]모르핀황산염")]) == []  # 이름의 뒷부분만 같은 다른 성분
    only = _nb(("2. 다음 환자에는 투여하지 말 것", ["4) 피모지드를 투여 받고 있는 환자(헬리코박터필로리 박멸을 위해 클래리트로마이신과 병용시에 한함.)"]))
    assert find_pairs([_row("1", "[M1]오메프라졸", only), _row("2", "[M2]클래리트로마이신")]) == []  # 함께 쓰는 것이 허가된 약
    allergy = _nb(("2. 다음 환자에는 투여하지 말 것", ["1) 아스피린에 과민반응 병력이 있는 환자"]))
    assert find_pairs([_row("1", "[M1]세레콕시브", allergy), _row("2", "[M2]아스피린")]) == []


def test_용량_조건이_붙은_병용_금기는_단정하지_않는다():
    nb = _nb(("2. 다음 환자에는 투여하지 말 것", ["3) 고용량(15 mg/주 이상)의 메토트렉세이트를 투여 중인 환자"]))
    got = find_pairs([_row("1", "[M1]덱시부프로펜", nb), _row("2", "[M2]메토트렉세이트")])
    assert got and got[0]["cond"] is True
    items = [{"item_seq": "1", "item_name": "가나정"}, {"item_seq": "2", "item_name": "다라정"}]
    head = answer_pairs(items, got)["headline"]
    assert "의사나 약사에게 확인하세요" in head and "함께 먹으면 안 되는 조합" not in head


def test_상담_답은_허가_문서_출처를_밝힌다():
    items = [{"item_seq": "1", "item_name": "가나정"}, {"item_seq": "2", "item_name": "다라정"}]
    p = {"item_seq_a": "1", "item_seq_b": "2", "prohbt_content": "원문", "remark": None, "source": "PERMIT", "cond": False}
    text = str(answer_pairs(items, [p]))
    assert "허가 문서에 함께 쓰지 말라고" in text and "DUR" not in text


def test_성분_이름의_염과_다른_표기():
    assert ingredient_names("[M1]카르바마제핀") == ["카르바마제핀", "카바마제핀"]
    assert "이소니아지드" in ingredient_names("[M1]이소니아지드")


def test_어린이에게_허가된_약은_안내하지_않는다():
    assert age_check.check("가", "만 6세 이상 소아 및 성인의 뇌전증", None, 10) is None
    assert age_check.check("가", "성인 제2형 당뇨병 환자의 혈당조절", None, 40) is None


def test_성인_효능과_소아_주의_문장을_안내한다():
    assert age_check.check("가", "성인 제2형 당뇨병 환자의 혈당조절", None, 14)["basis"] == "EFFICACY"
    nb = _nb(("8. 소아에 대한 투여", ["소아 환자에서 이 약의 안전성 및 유효성은 확립되지 않았다."]))
    hit = age_check.check("가", "우울증의 치료", nb, 13)
    assert hit["basis"] == "CAUTION"
    n = age_check.note([hit], 2013, "확인은 하시되, 임의로 복용을 중단하지 마세요.")
    assert n["category"] == "AGE" and "임의로 복용을 중단하지 마세요" in n["text"]


def test_영아에게만_해당하는_문장은_큰_어린이에게_안내하지_않는다():
    nb = _nb(("8. 소아에 대한 투여", ["6~12개월 사이의 소아 천식 환자에서의 안전성 및 유효성은 확립되지 않았다."]))
    assert age_check.check("가", "천식의 예방", nb, 12) is None


def test_한_글자를_잘못_읽은_약_이름의_후보를_찾는다():
    c = Catalog([("1", "솝튼정10밀리그램"), ("2", "칼퀀스정100밀리그램(아칼라브루티닙)"), ("3", "노바스크정5밀리그램")])
    assert c.find("손튼정10mg") == (["1"], True)
    assert c.find("노바스크정5mg")[0] == []  # 있는 이름은 건드리지 않는다
    assert c.find("전혀다른정")[0] == []


def test_약국_옆의_약_이름을_가리지_않는다():
    lines = ["조제약국 명칭", "세레원캡슐(실데나필)"]
    assert mask_org_neighbors(lines, {})[0][1] == lines[1]


def test_니다로_시작하는_글자가_든_약_이름을_읽는다():
    d = structure_rules(["처방전", "진료일:2026-12-01", "후라시닐정(메트로니다졸)", "1정 하루 3회 7일 식후 30분"])
    assert [x.name for x in d.drugs] and "메트로니다졸" in d.drugs[0].name


def test_함께_처방하는_약_분류():
    assert is_adjunct("232", "전문의약품")
    assert not is_adjunct("421", "전문의약품")
