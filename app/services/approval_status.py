"""승인 절차가 있는 약의 안내 단계(2026-12-15).

기준은 둘이다. ① 약이 승인 절차 대상인가(항암제·희귀·사전승인·중증질환·항암요법 병용 목록), ② 서류의 병명이 그 약의 허가 효능·효과 글에 적혀 있는가.
급여·비급여는 따지지 않는다. 이 서비스는 승인·동의를 받았는지 알 수 없으므로 판정하지 않고, 환자가 한 번 확인하도록만 안내한다.

단계(약마다):
  CHECK_ONCE   승인 대상 + 병명이 허가 효능에 있음 → 차분하게 한 번만 확인(상단 경고 없음)
  CONFIRM      승인 대상 + 병명이 있는데 허가 효능에서 못 찾음 → 허가 밖 사용일 수 있어 승인·동의 확인
  CONFIRM_NODX 승인 대상 + 병명이 적힌 서류가 없음 → 허가 범위를 못 봤으니 승인·동의 확인
승인 대상이 아닌 약은 이 안내에 들어오지 않는다. 문구는 약사 확인 대상이다.
"""
from __future__ import annotations

import re

CHECK_ONCE, CONFIRM, CONFIRM_NODX = "CHECK_ONCE", "CONFIRM", "CONFIRM_NODX"
ORDER = (CONFIRM, CONFIRM_NODX, CHECK_ONCE)  # 보여 주는 순서: 확인이 더 필요한 쪽 먼저
STOP = "임의로 끊지 마세요."
COMBO = "항암제는 혼자 쓸 때와 다른 약과 함께 쓸 때 허가·승인 기준이 따로 있어요. 함께 쓰는 약의 조합도 확인하세요."

NOTE = {
    CHECK_ONCE: ("승인 절차가 있는 약",
                 # 12/23: 같은 병이라도 치료 단계·이전 치료·검사 결과·단독/병용에 따라 허가 범위와 승인 기준이 다르다(사용자 지적)
                 "서류의 병명이 이 약의 허가 효능 글에 있어요. 다만 같은 병이라도 치료 단계(이전 치료를 받았는지, 효과가 없었는지), "
                 "검사 결과(유전자 변이 등), 혼자 쓰는지 다른 약과 함께 쓰는지에 따라 허가 범위와 승인 기준이 달라요. "
                 "아래 허가 효능의 조건이 지금 치료와 맞는지, 승인과 설명·동의를 받았는지 병원·약국에서 확인해 보세요. " + STOP),
    CONFIRM: ("허가 효능에서 병명을 찾지 못했어요",
              # 12/23: 기준은 약의 허가 효능 글이다. 서류 병명은 좁혀 찾는 데만 쓰고, 못 찾으면 허가 내용을 먼저 보여 준다.
              "서류의 병명과 같은 표현을 허가 효능 글에서 찾지 못했어요. 글자로 찾은 결과라 범위 밖이라는 뜻은 아니에요. "
              "아래 허가 내용이 처방 이유와 맞는지 의사·약사에게 확인하세요. " + STOP),
    CONFIRM_NODX: ("병명을 확인하지 못했어요",
                   "병명이 적힌 서류(진단서 등)가 없어 허가 범위를 확인하지 못했어요. 진단서를 올리면 병명을 대조해 드려요. "
                   "병원·약국에서 승인과 설명·동의를 받았는지 확인하세요. " + STOP),
}
ASK = {
    CHECK_ONCE: [("{d} 처방에 필요한 승인과 설명·동의 절차를 거쳤는지 알려 주세요.", "승인 절차가 있는 약은 처방 전에 절차를 거쳐요.", "INFO")],
    CONFIRM: [("{d}의 처방이 허가 범위 안인가요? 범위 밖이라면 승인 절차를 거쳤는지 알려 주세요.", "허가 범위 밖 사용은 승인 절차를 거쳐 쓰는 경우가 있어요.", "APR"),
              ("{d} 처방 때 설명을 듣고 동의서를 쓰는 절차가 있었는지 알려 주세요.", "허가 범위 밖 사용에는 환자 설명과 동의가 중요해요.", "APR")],
    CONFIRM_NODX: [("{d}의 처방이 허가 범위 안인가요? 승인과 설명·동의를 받았는지 알려 주세요.", "병명이 적힌 서류가 없어 이 서비스는 허가 범위를 확인하지 못했어요.", "APR")],
}
COMBO_ASK = ("함께 쓰는 약의 조합이 승인 기준에 맞는지 알려 주세요.", "항암 요법은 함께 쓰는 약의 조합에 승인 기준이 있을 수 있어요.", "APR")
BANNER = {
    CONFIRM: "◆ 서류의 병명을 허가 효능에서 찾지 못한 약이 있어요. 승인과 설명·동의를 받았는지 병원·약국에 확인하세요. " + STOP,
    CONFIRM_NODX: "◆ 병명을 확인하지 못한 승인 절차 약이 있어요. 승인과 설명·동의를 받았는지 병원·약국에 확인하세요. " + STOP,
}


def short_name(name: str) -> str:
    """'타그리소정80밀리그램(오시머티닙메실산염)' -> '타그리소정80밀리그램'"""
    return re.sub(r"\(.*?\)", "", name or "").strip() or (name or "")


def drug_names(names: list[str]) -> str:
    return ", ".join(short_name(n) for n in names)


def is_flagged(it: dict) -> bool:
    return bool(it.get("anticancer") or it.get("rare") or it.get("approval"))


def is_combo(items: list[dict]) -> bool:
    anti = sum(1 for it in items if it.get("anticancer"))
    return anti >= 2 or any("ANTICANCER_COMBO" in (it.get("approval") or []) for it in items)


def state_of(has_dx: bool, covered: bool) -> str:
    if not has_dx:
        return CONFIRM_NODX
    return CHECK_ONCE if covered else CONFIRM


EE_MAX = 220  # 허가 효능 원문을 앞에서 이만큼만 보여 준다(전체는 ② 의약품 허가 정보)


def _efficacy_excerpt(it: dict) -> str | None:
    """안내서 약(out_items)의 허가 효능·효과 문단을 앞부분만 원문 그대로 돌려준다."""
    paras = (((it.get("sections") or {}).get("efficacy") or {}).get("paragraphs")) or []
    text = " ".join(p.strip() for p in paras if p and p.strip())
    if not text:
        return None
    return text if len(text) <= EE_MAX else text[:EE_MAX].rstrip() + "…"


def build(items: list[dict], has_dx: bool, cover: dict[str, bool] | None, dx_names: list[str] | None = None) -> dict:
    """items: 안내서 약 목록(anticancer·rare·approval 표시 포함). cover: {item_seq: 병명이 허가 효능에 있는지}.
    반환: {notes:[{category,title,text,drugs}], banner, ask:[{question,reason,level}], alert_names:[…]}"""
    cover = cover or {}
    flagged = [it for it in items if is_flagged(it)]
    combo = is_combo(items)
    by: dict[str, list[str]] = {}
    for it in flagged:
        by.setdefault(state_of(has_dx, bool(cover.get(it.get("item_seq")))), []).append(it["item_name"])
    notes, ask = [], []
    for st in ORDER:
        if st not in by:
            continue
        title, text = NOTE[st]
        note = {"category": st, "title": title, "text": text + (" " + COMBO if combo else ""), "drugs": by[st]}
        if st in (CONFIRM, CHECK_ONCE):  # 허가 효능 원문(조건 포함)을 먼저, 서류 병명은 참고로
            note["efficacy"] = [{"drug": it["item_name"], "text": _efficacy_excerpt(it)}
                                for it in flagged if it["item_name"] in by[st]]
            note["dx_names"] = [n for n in (dx_names or []) if n][:5]
        if st == CONFIRM_NODX:
            note["upload_dx"] = True  # 화면: [진단서·진료내역 올리기](선택)
        notes.append(note)
        d = drug_names(by[st])  # 질문에 약 이름을 적어 어느 약인지 알 수 있게 한다
        ask.extend({"question": q.format(d=d), "reason": r, "level": lv} for q, r, lv in ASK[st])
    if combo and by:
        ask.append({"question": COMBO_ASK[0], "reason": COMBO_ASK[1], "level": COMBO_ASK[2]})
    worst = CONFIRM if CONFIRM in by else CONFIRM_NODX if CONFIRM_NODX in by else None
    alert = [n for st in (CONFIRM, CONFIRM_NODX) for n in by.get(st, [])]
    return {"notes": notes, "banner": BANNER.get(worst), "ask": ask, "alert_names": alert}
