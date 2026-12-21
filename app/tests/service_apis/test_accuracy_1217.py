"""12/17 시연(한소망·도하늘)에서 찾은 정확성 문제 고침 확인."""
import asyncio

from app.services import easy_words
from app.services.dur_relevance import adjust
from app.services.dx_match import core_terms, efficacy_sentences
from app.services.rule_structuring import _diagnoses


def _items():
    return [{"item_seq": "1", "dur_items": [{"type": "효능군중복", "label": "같은 효능 약 겹침 주의"},
                                            {"type": "특정연령대금기", "label": "연령 주의"}]},
            {"item_seq": "2", "dur_items": [{"type": "효능군중복"}, {"type": "노인주의"}, {"type": "임부금기"}]}]


def test_dup_tag_only_when_really_overlapping():
    items = _items()
    adjust(items, [], "F", 69)
    assert all(d["type"] != "효능군중복" for it in items for d in it["dur_items"])
    items = _items()
    adjust(items, [{"kind": "EFFECT", "seqs": ["1", "2"]}], "F", 69)
    assert sum(d["type"] == "효능군중복" for it in items for d in it["dur_items"]) == 2


def test_age_and_sex_items_muted_when_not_applicable():
    items = _items()
    adjust(items, [], "M", 64)
    by = {d["type"]: d for it in items for d in it["dur_items"]}
    assert by["특정연령대금기"]["muted"] and by["노인주의"]["muted"] and by["임부금기"]["muted"]
    items = _items()
    adjust(items, [], "F", 69)
    by = {d["type"]: d for it in items for d in it["dur_items"]}
    assert by["특정연령대금기"].get("muted") and not by["노인주의"].get("muted") and not by["임부금기"].get("muted")


def test_kcd_i10_misread_as_110_next_to_other_code():
    assert [d.kcd_code for d in _diagnoses(["질병분류기호J00,110"])] == ["J00", "I10"]


def test_dx_aliases_and_expression_differences():
    assert efficacy_sentences("감기로 인한 발열 및 동통", core_terms({"name": "급성 비인두염[감기]"}))
    assert efficacy_sentences("2. 고지혈증", core_terms({"name": "상세불명의 고지질혈증"}))
    assert efficacy_sentences("계절성 알레르기성 비염", core_terms({"name": "상세불명의 알레르기비염"}))


def test_single_drug_ai_call_uses_number_one(monkeypatch):
    seen = []

    async def fake(drugs):
        seen.append(drugs[0]["n"])
        return {1: {"use": "u", "how": "h", "caution": "c"}}

    monkeypatch.setattr(easy_words, "_simplify_batch", fake)
    easy_words._GUIDE_ONE_CACHE.clear()
    out = asyncio.run(easy_words.simplify_guide([{"n": 2, "name": "지르텍정", "efficacy": "비염"}]))
    assert seen == [1] and out == {2: {"use": "u", "how": "h", "caution": "c"}}


def test_elderly_item_emphasized_when_it_applies():
    items = [{"item_seq": "1", "dur_items": [{"type": "노인주의", "label": "고령자 주의"}]}]
    adjust(items, [], "F", 69)
    d = items[0]["dur_items"][0]
    assert d.get("applies") and "69세" in d["apply_note"] and not d.get("muted")


def test_prescribed_dose_line_from_document_only():
    from app.apis.v1.guide_routers import _with_rx, rx_text
    assert rx_text({"dose_per_time": 1, "dose_unit": "정", "times_per_day": 3, "total_days": 5, "timing_text": "식후 30분"}) == "1회 1정, 하루 3번, 5일, 식후 30분"
    assert rx_text({"dose_per_time": 0.5, "dose_unit": "정"}) == "1회 반정"
    assert rx_text({}) is None  # 읽은 값이 없으면 만들지 않는다
    out = _with_rx({"items": [{"item_seq": "1"}, {"item_seq": "2"}]}, [{"item_seq": "1", "times_per_day": 2}])
    assert out["items"][0]["rx"] == "하루 2번" and "rx" not in out["items"][1]


def test_dur_text_clean_and_type_note():
    from app.services.guide_builder import assemble_guide, clean_dur_text

    assert clean_dur_text('"임부에 대한 안전성 미확립.임신 말기에 투여시 위험"') == "임부에 대한 안전성 미확립. 임신 말기에 투여시 위험"
    assert clean_dur_text("1일 최대 0.5 mg.") == "1일 최대 0.5 mg."
    it = {"item_id": 1, "drug_name": "가", "item_seq": "1", "item_name": "가주", "ee": None, "ud": None,
          "dur_items": [{"dur_type": "노인주의", "prohbt_content": None, "remark": None}]}
    d = assemble_guide([it], [])["items"][0]["dur_items"][0]
    assert d["text"] is None and "65세 이상" in d["type_note"]


def test_dx_specific_names_from_certificate():
    from app.services.dx_match import core_terms, efficacy_sentences

    z = "계절성 및 다년성 알레르기성 비염, 알레르기성 결막염"
    assert efficacy_sentences(z, core_terms({"name": "기타 계절알레르기비염"}))
    l = "1) 원발성 고콜레스테롤혈증(이형접합 가족형 및 비가족형) 환자의 식이요법의 보조제"
    assert efficacy_sentences(l, core_terms({"name": "순수 고콜레스테롤혈증"}))


def test_noai_first_keeps_decimal():
    from app.apis.v1.guide_routers import _first

    assert _first("1회 0.5 mg을 먹습니다.이 약은 두통에 씁니다. 술은 피하세요.", 2) == "1회 0.5 mg을 먹습니다. 이 약은 두통에 씁니다."


def test_pregnancy_items_for_women_never_muted():
    """12/21: 여성은 나이와 관계없이 임부 금기를 그대로 보여 준다. 남성만 회색."""
    from app.services.dur_relevance import _relevance
    assert _relevance("임부금기", False, 7)[0] != "muted"
    assert _relevance("임부금기", False, 10)[0] != "muted"
    assert _relevance("임부금기", False, None)[0] != "muted"
    assert _relevance("임부금기", True, 30)[0] == "muted"
    assert _relevance("임부금기", False, 85)[0] is None  # 고령 여성도 기본 표시(회색 아님)
    assert _relevance("임부금기", False, 64)[0] is None
