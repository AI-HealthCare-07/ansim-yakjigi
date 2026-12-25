"""술 문구 찾기(12/24): 항목 제목과 관계없이 주의사항 전체에서 찾고, '수술'·첨가제·소독 솜은 술로 보지 않는다."""

from app.services import alcohol_notes as A
from app.services.chat_builder import answer_preset
from app.services.chat_safety import route_topic
from app.services.guide_builder import assemble_guide
from app.services.warning_split import alerts


def _nb(*articles):
    body = "".join(
        f'<ARTICLE title="{t}">' + "".join(f"<PARAGRAPH><![CDATA[{p}]]></PARAGRAPH>" for p in ps) + "</ARTICLE>" for t, ps in articles
    )
    return f"<DOC><SECTION>{body}</SECTION></DOC>"


CELEBREX = _nb(
    ("1. 경고", ["1) 매일 세잔 이상 정기적으로 술을 마시는 사람이 이 약을 복용해야 할 경우 반드시 의사 또는 약사와 상의해야 한다."]),
    ("5. 일반적 주의", ["외과수술을 받는 경우 주의한다."]),
)
ZYRTEC = _nb(("3. 이 약을 복용하는 동안 다음의 행위를 하지 말 것", ["1) 다른 항히스타민제와 마찬가지로 과량의 알코올과 함께 투여하지 않는다."]))


def test_finds_alcohol_text_in_any_article():
    a = A.summary(CELEBREX)
    assert a["kind"] == "CAUTION" and len(a["sentences"]) == 1 and "세잔 이상" in a["sentences"][0]
    assert "적게 마시면 안전하다는 뜻은 아니에요" in a["head"]  # 두 잔까지는 괜찮다는 뜻으로 읽히지 않게
    z = A.summary(ZYRTEC)
    assert z["kind"] == "AVOID" and z["head"].startswith("술은 피하세요")
    assert A.summary(_nb(("3. 하지 말 것", ["3) 이 약을 복용할 때에는 음주를 하지 않는다."])))["kind"] == "AVOID"


def test_surgery_and_additives_are_not_drinking():
    for t in ("외과수술을 받는 경우 주의한다", "입술이 부을 수 있다", "벤질알코올을 함유하므로 투여하지 않는다", "알코올 솜으로 닦는다",
              "다음주기 투여를 계속해서는 안 된다", "알코올성 간질환 환자", "비알코올성 지방간"):
        assert not A.is_drink(t), t


def test_no_text_never_means_it_is_safe():
    none = A.summary(_nb(("1. 이상반응", ["발진이 나타날 수 있다."])))
    assert none["kind"] is None and "안전하다는 뜻은 아니에요" in none["head"] and none["sentences"] == []
    neutral = A.summary(_nb(("4. 상호작용", ["이 약의 흡수는 알콜 또는 음식에 의해 영향을 받지 않는다."])))
    assert neutral["kind"] == "NEUTRAL" and "안전하다는 뜻은 아니에요" in neutral["head"]


def test_broken_xml_falls_back_to_saved_sentences():
    a = A.summary("<DOC><음주", [{"sentence": "복용 중 음주를 피할 것"}])
    assert a["kind"] == "AVOID" and a["sentences"] == ["복용 중 음주를 피할 것"]


def test_chat_answer_uses_original_sentences():
    items = [{"item_name": "쎄레브렉스", "ud": [], "warnings": [], "alcohol": A.summary(CELEBREX)}, {"item_name": "지르텍", "ud": [], "warnings": [], "alcohol": A.summary(ZYRTEC)},
             {"item_name": "무코스타", "ud": [], "warnings": [], "alcohol": A.summary(None)}]
    r = answer_preset("GEN-ALCOHOL", items)
    assert "세잔 이상" in r["content"] and "과량의 알코올" in r["content"] and len(r["citations"]) == 2
    assert "지르텍: 술은 피하세요" in r["headline"] and "무코스타: 술에 대한 문구를 찾지 못했어요. 안전하다는 뜻은 아니니" in r["headline"]
    assert "쎄레브렉스: 술에 대한 주의 문구가 있어요. 약사에게 문의하세요." in r["headline"] and "세잔" not in r["headline"]  # 첫 화면은 짧게, 원문은 펼쳐서
    assert "적게 마시면 안전하다는 뜻은 아니에요" in r["content"]
    assert len(r["visit_questions"]) == 1 and r["visit_questions"][0].startswith("쎄레브렉스, 무코스타")


def test_ethanol_means_drinking_but_not_solvent():
    a = A.summary(_nb(("6. 상호작용", ["프레가발린은 에탄올 및 로라제팜의 효과를 증강시킬 수 있다."])))
    assert a["kind"] == "CAUTION"
    for t in ("위령선·괄루근·하고초30%에탄올건조엑스", "용기의 마개를 에탄올로 소독한 후", "이 약은 에탄올(최대 2,400 mg 용량)을 함유하고 있다", "45 % 에탄올이 포함되어 있어"):
        assert not A.is_drink(t), t


def test_same_answer_drugs_are_grouped_in_one_line():
    items = [{"item_name": n, "ud": [], "warnings": [], "alcohol": A.summary(None)} for n in ("가정(성분)", "나정")]
    assert answer_preset("GEN-ALCOHOL", items)["headline"] == "가정, 나정: 술에 대한 문구를 찾지 못했어요. 안전하다는 뜻은 아니니 약사에게 문의하세요."


def test_surgery_question_is_not_routed_to_alcohol():
    assert route_topic("술을 마셔도 되나요?") == "GEN-ALCOHOL" and route_topic("낮술 한잔 괜찮아요?") == "GEN-ALCOHOL"
    assert route_topic("수술 전에 끊어야 하나요") != "GEN-ALCOHOL"


def test_alert_article_is_shown_first_in_guide():
    """'경고' 항목은 안내서의 주의할 점 맨 앞에 원문 그대로 나온다. 다른 항목은 섞이지 않는다."""
    a = alerts(CELEBREX)
    assert [x["sentence"][:10] for x in a] == ["1) 매일 세잔 이"] and a[0]["article_title"] == "1. 경고"
    assert alerts(ZYRTEC) == [] and alerts(None) == [] and alerts("<DOC>경고") == []
    assert alerts(_nb(("임부에 대한 투여 (1. 경고 항 참조)", ["가"]), ("&#160;경고 및 주의사항", ["나"])))[0]["sentence"] == "나"
    g = assemble_guide([{"drug_name": "가", "item_seq": "1", "item_name": "가", "warnings": a + [{"warning_type": "ADVERSE", "sentence": "발진", "is_emergency": False}]}], [])
    shown = [w for w in g["items"][0]["warnings"] if w["sentences"]]
    assert shown[0]["type"] == "ALERT" and shown[0]["sentences"][0]["text"].startswith("1) 매일 세잔 이상")
