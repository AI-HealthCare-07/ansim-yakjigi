from app.services.approval_status import CHECK_ONCE, CONFIRM, CONFIRM_NODX, build, is_combo, state_of
from app.services.guide_builder import assemble_guide


def _it(seq, name, **kw):
    return {"item_seq": seq, "item_name": name, **kw}


def test_단계_결정():
    assert state_of(True, True) == CHECK_ONCE
    assert state_of(True, False) == CONFIRM
    assert state_of(False, False) == CONFIRM_NODX and state_of(False, True) == CONFIRM_NODX


def test_병명이_허가_효능에_있으면_상단_경고_없이_한번만_확인():
    r = build([_it("1", "타그리소정", anticancer=True)], True, {"1": True})
    assert r["banner"] is None and r["alert_names"] == []
    assert r["notes"][0]["category"] == CHECK_ONCE and "임의로 끊지 마세요" in r["notes"][0]["text"]
    assert [a["level"] for a in r["ask"]] == ["INFO"]
    assert r["ask"][0]["question"].startswith("타그리소정 처방에")  # 어느 약인지 이름을 적는다


def test_허가_효능에서_못_찾으면_승인_동의_확인과_상단_안내():
    r = build([_it("1", "타그리소정", anticancer=True)], True, {"1": False})
    assert r["notes"][0]["category"] == CONFIRM and r["banner"] and r["alert_names"] == ["타그리소정"]
    assert "범위 밖이라는 뜻은 아니에요" in r["notes"][0]["text"]
    assert any("동의" in a["question"] for a in r["ask"]) and all(a["level"] == "APR" for a in r["ask"])


def test_병명_서류가_없으면_확인_못함():
    r = build([_it("1", "희귀약정", rare=True)], False, {})
    assert r["notes"][0]["category"] == CONFIRM_NODX and "진단서를 올리면" in r["notes"][0]["text"] and r["banner"]


def test_승인_대상이_아닌_약은_안내에_들어오지_않는다():
    r = build([_it("1", "가나다정")], True, {"1": False})
    assert r == {"notes": [], "banner": None, "ask": [], "alert_names": []}


def test_약마다_단계가_따로_나뉜다():
    items = [_it("1", "타그리소정", anticancer=True), _it("2", "항암제B", anticancer=True)]
    r = build(items, True, {"1": True, "2": False})
    cats = {n["category"]: n["drugs"] for n in r["notes"]}
    assert cats[CONFIRM] == ["항암제B"] and cats[CHECK_ONCE] == ["타그리소정"] and r["notes"][0]["category"] == CONFIRM
    assert r["alert_names"] == ["항암제B"]


def test_병용_조합_안내는_항암제가_둘_이상이거나_병용_목록일_때만():
    assert not is_combo([_it("1", "A", anticancer=True)])
    assert is_combo([_it("1", "A", anticancer=True), _it("2", "B", anticancer=True)])
    assert is_combo([_it("1", "A", approval=["ANTICANCER_COMBO"])])
    r = build([_it("1", "A", anticancer=True)], True, {"1": True})
    assert "조합" not in r["notes"][0]["text"] and not any("조합" in a["question"] for a in r["ask"])
    r2 = build([_it("1", "A", anticancer=True), _it("2", "B", anticancer=True)], True, {"1": True, "2": True})
    assert "조합" in r2["notes"][0]["text"] and any("조합" in a["question"] for a in r2["ask"])


def test_급여_비용_문구가_없다():
    r = build([_it("1", "A", anticancer=True)], True, {"1": False})
    txt = str(r)
    assert not any(w in txt for w in ("본인부담", "비급여", "급여", "심평원", "비용"))


def test_안내서에_연결된다():
    it = {"item_id": 1, "drug_name": "x", "item_seq": "1", "item_name": "타그리소정", "entp_name": "x", "ee": None, "ud": None,
          "storage": None, "change_date": None, "dur_items": [], "status": None, "warnings": [], "anticancer": True}
    g = assemble_guide([it], [], [], None, None, approval_dx=(True, {"1": True}))
    assert g["approval_banner"] is None and g["approval_notes"][0]["category"] == CHECK_ONCE
    g = assemble_guide([it], [], [], None, None, approval_dx=(True, {"1": False}))
    assert g["approval_banner"] and g["approval_notes"][0]["category"] == CONFIRM


def test_병명을_못_찾으면_허가_효능_원문을_먼저_보인다():
    """12/23: 기준은 약의 허가 효능 글. 대조에 실패하면 허가 효능 원문과 서류 병명(참고)을 함께 돌려준다."""
    it = _it("1", "타그리소정", anticancer=True)
    it["sections"] = {"efficacy": {"paragraphs": ["EGFR 변이 양성 국소 진행성 또는 전이성 비소세포폐암 환자의 치료"]}}
    r = build([it], True, {"1": False}, ["C34.9 상세불명의 기관지 또는 폐의 악성 신생물"])
    n = r["notes"][0]
    assert n["efficacy"][0]["text"].startswith("EGFR 변이") and n["dx_names"] == ["C34.9 상세불명의 기관지 또는 폐의 악성 신생물"]
    assert "아래 허가 내용이 처방 이유와 맞는지" in n["text"]
    r2 = build([_it("1", "희귀약정", rare=True)], False, {})
    assert r2["notes"][0].get("upload_dx") is True


def test_같은_병이라도_치료_단계와_병용에_따라_기준이_다르다고_알린다():
    """12/23 사용자 지적: 전립선암도 이전 항암 치료 여부에 따라 적응증이 나뉘고, 항암제는 단독·병용 모두 허가·승인 대상이다."""
    it = _it("1", "아비라테론정", anticancer=True)
    it["sections"] = {"efficacy": {"paragraphs": ["전신화학요법을 받지 않은 전이성 거세저항성 전립선암 환자에서 프레드니솔론과 병용"]}}
    r = build([it], True, {"1": True})
    n = r["notes"][0]
    assert n["category"] == CHECK_ONCE and "치료 단계" in n["text"] and "함께 쓰는지" in n["text"]
    assert n["efficacy"][0]["text"].startswith("전신화학요법을 받지 않은")


def test_호르몬_항암제와_면역조절_항암제도_항암제로_본다():
    """12/23 사용자 지적: 항암 승인 절차를 밟는 약은 호르몬제라도 모두 항암제로 처리한다."""
    from app.services.guide_builder import is_anticancer

    for atc in ("L02BG04", "L02BX03", "L02BB04", "L02BA01", "L02AB01", "L04AX04", "L04AX02", "L04AX06", "L01EA01"):
        assert is_anticancer(None, None, atc), atc
    assert not is_anticancer(None, None, "L04AD02")  # 타크로리무스(이식 면역억제제)는 항암 승인 대상이 아니다
