"""승인 절차가 있는 약의 안내 단계(2026-12-15).

기준은 둘이다. ① 약이 승인 절차 대상인가(항암제·희귀·사전승인·중증질환·항암요법 병용 목록), ② 서류의 병명이 그 약의 허가 효능·효과 글에 적혀 있는가.
급여·비급여는 따지지 않는다. 이 서비스는 승인·동의를 받았는지 알 수 없으므로 판정하지 않고, 환자가 한 번 확인하도록만 안내한다.

단계(약마다):
  CHECK_ONCE   승인 대상 + 병명이 허가 효능에 있음 → 차분하게 한 번만 확인(상단 경고 없음)
  CONFIRM      승인 대상 + 병명이 있는데 허가 효능에서 못 찾음 → 허가 밖 사용일 수 있어 승인·동의 확인
  CONFIRM_NODX 승인 대상 + 병명이 적힌 서류가 없음 → 허가 범위를 못 봤으니 승인·동의 확인
  CHECK_SEVERE 먹는 면역억제제 + 병명이 허가 효능에 있음 → 사용 조건만 차분히 안내
  OFFLABEL     그 밖의 모든 약 + 병명이 있는데 허가 효능에서 못 찾음 → 상단 경고 없이 확인 안내(12/24)
항암제는 약마다 병명을 견준 뒤, 함께 쓰는 조합도 심평원 자료(hira_cases)와 견주어 사례를 보여 준다. 문구는 약사 확인 대상이다.
승인 여부는 병원에, 약 정보는 약국에 묻도록 나눈다(신청은 병원이 하고 결과도 병원이 통보받는다).
"""
from __future__ import annotations

import re

CHECK_ONCE, CONFIRM, CONFIRM_NODX = "CHECK_ONCE", "CONFIRM", "CONFIRM_NODX"
CHECK_SEVERE, OFFLABEL, REGIMEN = "CHECK_SEVERE", "OFFLABEL", "REGIMEN"
ORDER = (CONFIRM, CONFIRM_NODX, CHECK_ONCE, CHECK_SEVERE)  # 보여 주는 순서: 확인이 더 필요한 쪽 먼저
STOP = "확인은 하시되, 임의로 복용을 중단하지 마세요."
COMBO = "항암제는 혼자 쓸 때와 다른 약과 함께 쓸 때 허가·승인 기준이 따로 있어요. 함께 쓰는 약의 조합도 확인하세요."

NOTE = {
    CHECK_ONCE: ("승인 절차가 있는 약",
                 # 12/23: 같은 병이라도 치료 단계·이전 치료·검사 결과·단독/병용에 따라 허가 범위와 승인 기준이 다르다(사용자 지적)
                 "서류의 병명이 이 약의 허가된 효능에 적혀 있어요. 같은 병이라도 치료 단계(이전 치료와 그 효과), 검사 결과(유전자 변이 등), 함께 쓰는 약에 따라 허가 범위와 승인 기준이 다를 수 있어요. "
                 "허가된 조건이 지금 받는 치료와 맞는지, 필요한 승인과 동의 절차를 마쳤는지 병원에 확인해 보세요. " + STOP),
    CONFIRM: ("허가된 효능에서 병명을 찾지 못한 약",
              # 12/23: 기준은 약의 허가 효능 글이다. 서류 병명은 좁혀 찾는 데만 쓰고, 못 찾으면 허가 내용을 먼저 보여 준다.
              "서류의 병명을 이 약의 허가된 효능에서 찾지 못했어요. 표현이 달라 찾지 못했을 수도 있어서, 허가 범위 밖이라는 뜻은 아니에요. "
              "처방한 이유와 심평원 승인을 받았는지 병원에 확인하세요. 약을 먼저 쓰고 나중에 승인을 신청하는 경우도 있어요. " + STOP),
    CONFIRM_NODX: ("병명을 확인하지 못한 약",
                   "병명이 적힌 서류가 없어 허가 범위를 확인하지 못했어요. 진단서를 올리시면 허가된 효능에 병명이 있는지 찾아 드려요. "
                   "필요한 승인과 동의 절차를 마쳤는지 병원에 확인하세요. " + STOP),
    CHECK_SEVERE: ("사용 조건을 확인할 약",
                   "서류의 병명이 이 약의 허가된 효능에 적혀 있어요. 이 약은 이전 치료, 나이, 함께 쓰는 약에 따라 사용 조건이 달라요. "
                   "허가된 조건이 지금 받는 치료와 맞는지 병원에 확인해 보세요. " + STOP),
}
OFFLABEL_NOTE = ("처방 이유를 확인할 약",
                 "서류의 병명을 이 약의 허가된 효능에서 찾지 못했어요. 위장약이나 영양제처럼 다른 증상 때문에 함께 처방된 약일 수 있어서, 허가 범위 밖이라는 뜻은 아니에요. "
                 "처방한 이유는 병원에, 약의 효능과 먹는 법은 약국에 물어보세요. " + STOP)
OFFLABEL_ASK = ("{d}은(는) 어떤 증상 때문에 처방하셨나요? 허가된 효능이 아니라면 필요한 승인을 받았는지, 신청 중인지 알려 주세요.",
                "서류의 병명을 이 약의 허가된 효능에서 찾지 못했어요.", "INFO")
APPLY_ASK = ("심평원 승인을 받았나요, 신청 중인가요? 신청한 날짜와 승인번호(또는 요법코드)를 알려 주세요.", "승인은 병원이 신청하고 결과도 병원이 받아서, 약국에서는 알기 어려워요.", "APR")
CONSENT_ASK = ("제가 서명한 투약 동의서 사본을 받을 수 있나요?", "허가 범위 밖의 항암 치료는 병원이 환자에게 설명하고 동의서를 받아야 해요.", "APR")
HIRA_LIMIT = "병원에서 맞는 항암 주사는 이 처방전에 없을 수 있어요. 함께 맞는 주사가 있으면 결과가 달라질 수 있어요."
REGIMEN_TEXT = {
    ("NO",): "같은 암에서 이 {w}이 승인되지 않은 사례가 있어요. 이 병원에서 승인을 받았는지 꼭 확인하세요. 신청 당시의 결과라서 지금은 다를 수 있어요.",
    ("NO", "+"): "같은 암에서 이 {w}이 승인되지 않은 사례와 인정된 사례가 함께 있어요. 치료 단계와 검사 결과에 따라 달라요. 내 치료가 어디에 해당하는지 병원에 확인하세요.",
    ("NOTICE",): "심평원 공고에 실린 {w}이에요. 공고의 대상과 치료 단계가 지금 받는 치료와 맞는지 병원에 확인하세요.",
    ("OK",): "허가 범위 밖이지만, 심평원이 신청한 병원에만 인정한 {w}이에요. 이 병원도 신청했는지 확인하세요.",
    ("OTHER",): "이 조합은 심평원 공개 자료에 다른 암의 치료로만 실려 있어요. 어떤 절차를 거쳐 처방했는지 병원에 확인하세요.",
    ("NONE",): "이 조합은 심평원 공개 자료에서 찾지 못했어요. 승인되지 않았다는 뜻은 아니에요. 함께 쓰는 이유와 거친 절차를 병원에 확인하세요.",
}
BEFORE = "공고가 시행되기 전에 처방된 약이에요. 처방할 때 어떤 절차를 거쳤는지 병원에 확인하세요."
ASK = {
    CHECK_ONCE: [("{d} 처방에 필요한 승인과 동의 절차를 마쳤는지 알려 주세요.", "처방하기 전에 승인 절차가 필요할 수 있는 약이에요.", "INFO")],
    CONFIRM: [("{d}의 처방이 허가 범위 안인가요? 범위 밖이라면 승인을 받았는지 알려 주세요.", "허가 범위 밖으로 쓰려면 승인이 필요한 경우가 있어요.", "APR"),
              ("{d}을(를) 처방할 때 설명을 듣고 동의서를 썼는지 알려 주세요.", "허가 범위 밖으로 쓸 때는 환자의 이해와 동의가 중요해요.", "APR")],
    CONFIRM_NODX: [("{d}의 처방이 허가 범위 안인가요? 필요한 승인과 동의 절차를 마쳤는지 알려 주세요.", "병명이 적힌 서류가 없어 허가 범위를 확인하지 못했어요.", "APR")],
}
COMBO_ASK = ("함께 쓰는 약의 조합이 승인 기준에 맞는지 알려 주세요.", "항암제는 함께 쓰는 약의 조합마다 승인 기준이 있을 수 있어요.", "APR")
BANNER = {
    CONFIRM: "◆ 서류의 병명을 허가된 효능에서 찾지 못한 약이 있어요. 필요한 승인과 동의 절차를 마쳤는지 병원에 확인하세요. " + STOP,
    CONFIRM_NODX: "◆ 승인 절차가 필요할 수 있는 약인데 병명을 확인하지 못했어요. 필요한 승인과 동의 절차를 마쳤는지 병원에 확인하세요. " + STOP,
}


BANNER_REGIMEN = "◆ 심평원 자료를 참조한 결과, 같은 암에서 승인되지 않은 사례가 있는 항암 치료예요. 승인을 받았는지, 신청 중인지 병원에 확인하세요. " + STOP

# 항암제 조합을 공개 자료에서 찾지 못했거나 다른 암의 치료로만 실려 있을 때(12/24): 판정하지 않고 확인만 권한다
BANNER_COMBO = "◆ 함께 처방된 항암제 조합을 심평원 공개 자료의 같은 암에서 찾지 못했어요. 승인되지 않았다는 뜻은 아니에요. 함께 쓰는 이유와 승인 절차를 병원에 확인하세요. " + STOP


def short_name(name: str) -> str:
    """'타그리소정80밀리그램(오시머티닙메실산염)' -> '타그리소정80밀리그램'. 괄호 안에 괄호가 있어도 첫 괄호 앞까지만 쓴다."""
    return re.split(r"[(（]", name or "")[0].strip() or (name or "")


def drug_names(names: list[str]) -> str:
    return ", ".join(short_name(n) for n in names)


def is_flagged(it: dict) -> bool:
    return bool(it.get("anticancer") or it.get("rare") or it.get("approval") or it.get("severe"))


def is_combo(items: list[dict]) -> bool:
    anti = sum(1 for it in items if it.get("anticancer"))
    return anti >= 2 or any("ANTICANCER_COMBO" in (it.get("approval") or []) for it in items)


def state_of(has_dx: bool, covered: bool, severe_only: bool = False) -> str:
    if not has_dx:
        return CONFIRM_NODX
    if covered:
        return CHECK_SEVERE if severe_only else CHECK_ONCE
    return CONFIRM


def _severe_only(it: dict) -> bool:
    return bool(it.get("severe") and not (it.get("anticancer") or it.get("rare") or it.get("approval")))


EE_MAX = 220  # 허가 효능 원문을 앞에서 이만큼만 보여 준다(전체는 ② 의약품 허가 정보)


def _efficacy_excerpt(it: dict, found: list[str] | None = None) -> str | None:
    """안내서 약(out_items)의 허가 효능·효과 원문. 서류 병명이 든 문장을 찾았으면 그 문장을, 아니면 앞부분을 돌려준다."""
    if found:
        t = " … ".join(found)
        return t if len(t) <= 420 else t[:420].rstrip() + "…"
    paras = (((it.get("sections") or {}).get("efficacy") or {}).get("paragraphs")) or []
    text = " ".join(p.strip() for p in paras if p and p.strip())
    if not text:
        return None
    return text if len(text) <= EE_MAX else text[:EE_MAX].rstrip() + "…"


def _regimen_note(reg: dict | None, covered: bool) -> tuple[dict | None, bool]:
    """심평원 요법 자료와 견준 안내. (안내, 상단 경고가 필요한지). 허가된 병에 약 하나만 쓰면 다른 단계의 사례가 섞여 불안을 주므로 보여 주지 않는다."""
    if not reg or not reg["known_cancer"] or (not reg["combo"] and covered):
        return None, False
    kinds = tuple(reg["kinds"])
    if "NO" in kinds:
        key = ("NO",) if kinds == ("NO",) else ("NO", "+")
    elif kinds:
        key = ("NOTICE",) if "NOTICE" in kinds else ("OK",)
    elif not reg["combo"]:
        return None, False
    else:
        key = ("OTHER",) if reg["other"] else ("NONE",)
    text = REGIMEN_TEXT[key].format(w="조합" if reg["combo"] else "약의 단독 요법")
    if any(c.get("before_notice") for c in reg["cases"]):
        text += " " + BEFORE
    return ({"category": REGIMEN, "title": "심평원 자료를 참조한 결과", "text": f"{text} {HIRA_LIMIT} {STOP}", "drugs": reg["drugs"], "cases": reg["cases"], "result": "+".join(key)},
            key == ("NO",))


def build(items: list[dict], has_dx: bool, cover: dict | None, dx_names: list[str] | None = None, regimen: dict | None = None, general: dict | None = None) -> dict:
    """items: 안내서 약 목록(anticancer·rare·severe·approval 표시 포함). cover: {item_seq: 병명이 든 허가 효능 문장 목록(또는 참·거짓)}.
    regimen: hira_cases.regimen_cases 결과. general: {item_seq: hira_cases.general_cases 결과}.
    반환: {notes:[{category,title,text,drugs,cases?}], banner, ask:[{question,reason,level}], alert_names:[…]}"""
    cover, general = cover or {}, general or {}
    sents = {k: v for k, v in cover.items() if isinstance(v, list)}
    flagged = [it for it in items if is_flagged(it)]
    combo = is_combo(items)
    by: dict[str, list[str]] = {}
    for it in flagged:
        by.setdefault(state_of(has_dx, bool(cover.get(it.get("item_seq"))), _severe_only(it)), []).append(it["item_name"])
    notes, ask = [], []
    anti = [it for it in items if it.get("anticancer")]
    reg_note, reg_alert = _regimen_note(regimen if has_dx else None, bool(anti) and all(cover.get(it.get("item_seq")) for it in anti))
    if reg_note:
        notes.append(reg_note)
    for st in ORDER:
        if st not in by:
            continue
        title, text = NOTE[st]
        note = {"category": st, "title": title, "text": text + (" " + COMBO if combo and not reg_note and st != CHECK_SEVERE else ""), "drugs": by[st]}
        if st in (CONFIRM, CHECK_ONCE, CHECK_SEVERE):  # 허가 효능 원문(조건 포함)을 먼저, 서류 병명은 참고로
            note["efficacy"] = [{"drug": it["item_name"], "text": _efficacy_excerpt(it, sents.get(it.get("item_seq")))}
                                for it in flagged if it["item_name"] in by[st]]
            note["dx_names"] = [n for n in (dx_names or []) if n][:5]
            cs = [dict(c, drug=it["item_name"]) for it in flagged if it["item_name"] in by[st] and st == CONFIRM for c in general.get(it.get("item_seq")) or []]
            if cs:
                note["cases"] = cs
        if st == CONFIRM_NODX:
            note["upload_dx"] = True  # 화면: [진단서·진료내역 올리기](선택)
        notes.append(note)
        d = drug_names(by[st])  # 질문에 약 이름을 적어 어느 약인지 알 수 있게 한다
        ask.extend({"question": q.format(d=d), "reason": r, "level": lv} for q, r, lv in ASK.get(st, []))
    if combo and by and not reg_note:
        ask.append({"question": COMBO_ASK[0], "reason": COMBO_ASK[1], "level": COMBO_ASK[2]})
    if reg_note and regimen["combo"]:
        ask.append({"question": COMBO_ASK[0], "reason": COMBO_ASK[1], "level": COMBO_ASK[2]})
    if CONFIRM in by or reg_alert:  # 승인 여부는 병원만 안다
        ask.extend({"question": q, "reason": r, "level": lv} for q, r, lv in ((APPLY_ASK, CONSENT_ASK) if anti else (APPLY_ASK,)))
    in_reg = set(reg_note["drugs"]) if reg_note else set()  # 항암 요법에 함께 쓰는 스테로이드 등은 위 조합 안내에 들어 있다
    plain = [it for it in items if not is_flagged(it) and it["item_name"] not in in_reg and has_dx and it.get("item_seq") in cover and not cover.get(it.get("item_seq"))
             and not (it.get("adjunct") and any(cover.values()))]  # 12/25: 다른 약이 병명과 맞으면, 함께 처방한 위장약·영양제 등은 따로 묻지 않는다
    if plain:  # 그 밖의 모든 약: 상단 경고 없이 약 이름과 허가 효능을 보여 준다
        names = [it["item_name"] for it in plain]
        note = {"category": OFFLABEL, "title": OFFLABEL_NOTE[0], "text": OFFLABEL_NOTE[1], "drugs": names,
                "efficacy": [{"drug": it["item_name"], "text": _efficacy_excerpt(it)} for it in plain], "dx_names": [n for n in (dx_names or []) if n][:5]}
        cs = [dict(c, drug=it["item_name"]) for it in plain for c in general.get(it.get("item_seq")) or []]
        if cs:
            note["cases"] = cs
        notes.append(note)
        ask.append({"question": OFFLABEL_ASK[0].format(d=drug_names(names)), "reason": OFFLABEL_ASK[1], "level": OFFLABEL_ASK[2]})
    worst = CONFIRM if CONFIRM in by else CONFIRM_NODX if CONFIRM_NODX in by else None
    alert = [n for st in (CONFIRM, CONFIRM_NODX) for n in by.get(st, [])]
    banner = BANNER.get(worst)
    if reg_alert:
        banner = BANNER_REGIMEN
        alert += [n for n in reg_note["drugs"] if n not in alert]
    elif not banner and len(anti) >= 2 and reg_note and reg_note["result"] in ("NONE", "OTHER"):
        banner = BANNER_COMBO
        alert += [n for n in reg_note["drugs"] if n not in alert]
    return {"notes": notes, "banner": banner, "ask": ask, "alert_names": alert}
