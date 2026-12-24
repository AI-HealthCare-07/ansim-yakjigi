from app.services.approval_status import BANNER_COMBO, BANNER_REGIMEN, CHECK_ONCE, CHECK_SEVERE, CONFIRM, CONFIRM_NODX, OFFLABEL, REGIMEN, build, is_combo, short_name, state_of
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
    assert r["notes"][0]["category"] == CHECK_ONCE and "확인은 하시되, 임의로 복용을 중단하지 마세요" in r["notes"][0]["text"]
    assert [a["level"] for a in r["ask"]] == ["INFO"]
    assert r["ask"][0]["question"].startswith("타그리소정 처방에")  # 어느 약인지 이름을 적는다


def test_허가_효능에서_못_찾으면_승인_동의_확인과_상단_안내():
    r = build([_it("1", "타그리소정", anticancer=True)], True, {"1": False})
    assert r["notes"][0]["category"] == CONFIRM and r["banner"] and r["alert_names"] == ["타그리소정"]
    assert "범위 밖이라는 뜻은 아니에요" in r["notes"][0]["text"]
    assert any("동의" in a["question"] for a in r["ask"]) and all(a["level"] == "APR" for a in r["ask"])


def test_병명_서류가_없으면_확인_못함():
    r = build([_it("1", "희귀약정", rare=True)], False, {})
    assert r["notes"][0]["category"] == CONFIRM_NODX and "진단서를 올리시면" in r["notes"][0]["text"] and r["banner"]


def test_그_밖의_약도_병명을_못_찾으면_상단_경고_없이_확인을_안내한다():
    r = build([_it("1", "가나다정(가나)")], True, {"1": []}, ["G47.0 불면증"])
    assert r["banner"] is None and r["alert_names"] == [] and r["notes"][0]["category"] == OFFLABEL
    assert "범위 밖이라는 뜻은 아니에요" in r["notes"][0]["text"] and "병원에" in r["notes"][0]["text"] and "약국에" in r["notes"][0]["text"]
    assert r["ask"][0]["question"].startswith("가나다정은(는)") and r["ask"][0]["level"] == "INFO"


def test_그_밖의_약은_병명을_찾았거나_견줄_수_없으면_안내하지_않는다():
    empty = {"notes": [], "banner": None, "ask": [], "alert_names": []}
    assert build([_it("1", "가나다정")], True, {"1": ["불면증의 치료"]}) == empty
    assert build([_it("1", "가나다정")], True, {}) == empty  # 허가 효능 글이 없는 약
    assert build([_it("1", "가나다정")], False, {}) == empty  # 병명 서류 없음


def test_면역억제제는_허가된_병이면_사용_조건만_안내한다():
    r = build([_it("1", "타그랍캡슐", severe=True)], True, {"1": ["신이식에서의 거부반응의 억제"]})
    assert r["notes"][0]["category"] == CHECK_SEVERE and r["banner"] is None
    assert build([_it("1", "타그랍캡슐", severe=True)], True, {"1": []})["notes"][0]["category"] == CONFIRM


def _reg(kinds, combo=True, other=False, **case):
    return {"drugs": ["A", "B"], "combo": combo, "kinds": kinds, "other": other, "known_cancer": True, "cases": [dict({"kind": k}, **case) for k in kinds]}


def test_불승인_사례만_있는_병용은_각각_허가된_약이어도_상단에_안내한다():
    its = [_it("1", "A", anticancer=True), _it("2", "B", anticancer=True)]
    ok = {"1": ["유방암"], "2": ["유방암"]}
    r = build(its, True, ok, None, _reg(["NO"]))
    assert r["notes"][0]["category"] == REGIMEN and "승인되지 않은 사례" in r["banner"] and r["alert_names"] == ["A", "B"]
    assert any("신청 중" in a["question"] for a in r["ask"]) and any("동의서" in a["question"] for a in r["ask"])
    r = build(its, True, ok, None, _reg(["NO", "NOTICE"]))
    assert r["banner"] is None and "함께 있어요" in r["notes"][0]["text"]
    r = build(its, True, ok, None, _reg([]))
    assert r["banner"] == BANNER_COMBO and "승인되지 않았다는 뜻은 아니에요" in r["notes"][0]["text"]  # 12/24: 못 찾은 조합도 맨 위에서 확인을 권한다


def test_허가된_병의_단독_항암제에는_다른_단계의_사례를_보이지_않는다():
    r = build([_it("1", "A", anticancer=True)], True, {"1": ["비소세포폐암"]}, None, _reg(["NO", "OK"], combo=False))
    assert [n["category"] for n in r["notes"]] == [CHECK_ONCE] and r["banner"] is None


def test_처방일이_공고_시행일보다_앞서면_알린다():
    its = [_it("1", "A", anticancer=True), _it("2", "B", anticancer=True)]
    r = build(its, True, {"1": ["암"], "2": ["암"]}, None, _reg(["NOTICE"], before_notice=True))
    assert "공고가 시행되기 전에 처방" in r["notes"][0]["text"]


def test_괄호가_겹친_약_이름():
    assert short_name("소라닙정200밀리그램(소라페닙토실레이트(미분화))") == "소라닙정200밀리그램"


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
    assert not any(w in txt for w in ("본인부담", "비급여", "급여", "비용"))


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
    assert "처방한 이유와 심평원 승인을 받았는지" in n["text"]
    r2 = build([_it("1", "희귀약정", rare=True)], False, {})
    assert r2["notes"][0].get("upload_dx") is True


def test_같은_병이라도_치료_단계와_병용에_따라_기준이_다르다고_알린다():
    """12/23 사용자 지적: 전립선암도 이전 항암 치료 여부에 따라 적응증이 나뉘고, 항암제는 단독·병용 모두 허가·승인 대상이다."""
    it = _it("1", "아비라테론정", anticancer=True)
    it["sections"] = {"efficacy": {"paragraphs": ["전신화학요법을 받지 않은 전이성 거세저항성 전립선암 환자에서 프레드니솔론과 병용"]}}
    r = build([it], True, {"1": True})
    n = r["notes"][0]
    assert n["category"] == CHECK_ONCE and "치료 단계" in n["text"] and "함께 쓰는 약에 따라" in n["text"]
    assert n["efficacy"][0]["text"].startswith("전신화학요법을 받지 않은")


def test_호르몬_항암제와_면역조절_항암제도_항암제로_본다():
    """12/23 사용자 지적: 항암 승인 절차를 밟는 약은 호르몬제라도 모두 항암제로 처리한다."""
    from app.services.guide_builder import is_anticancer

    for atc in ("L02BG04", "L02BX03", "L02BB04", "L02BA01", "L02AB01", "L04AX04", "L04AX02", "L04AX06", "L01EA01"):
        assert is_anticancer(None, None, atc), atc
    assert not is_anticancer(None, None, "L04AD02")  # 타크로리무스(이식 면역억제제)는 항암 승인 대상이 아니다


def _combo(kinds, other=(), known=True):
    items = [{"item_seq": "1", "item_name": "넥사바정200밀리그램(소라페닙)", "anticancer": True}, {"item_seq": "2", "item_name": "스티바가정40밀리그램(레고라페닙)", "anticancer": True}]
    reg = {"known_cancer": known, "combo": True, "kinds": list(kinds), "other": list(other), "cases": [], "drugs": [i["item_name"] for i in items]}
    return build(items, True, {"1": True, "2": True}, ["간세포암종"], regimen=reg)


def test_unknown_anticancer_combo_is_told_first():
    """12/24 시험(T067·T068·T070·T073): 약마다 허가 효능에 병명이 있어도, 조합을 공개 자료에서 찾지 못하면 맨 위에서 확인을 권한다."""
    for out in (_combo([]), _combo([], ["폐암"])):
        assert out["banner"] == BANNER_COMBO and len(out["alert_names"]) == 2
    assert "승인되지 않았다는 뜻은 아니에요" in BANNER_COMBO  # 판정하지 않는다
    assert _combo(["NOTICE"])["banner"] is None              # 공고에 실린 조합은 맨 위에 올리지 않는다
    assert _combo(["NO"])["banner"] == BANNER_REGIMEN
