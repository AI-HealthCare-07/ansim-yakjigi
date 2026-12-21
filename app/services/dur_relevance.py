"""안내서 DUR 표시를 이 회원·이 처방에 맞춘다(12/17). 항목은 지우지 않고(효능군중복 제외) 해당 없으면 회색(muted)으로 둔다.
- 효능군중복: 이 처방에 같은 효능군 약이 실제로 둘 이상 있을 때만 약 옆에 표시한다. 혼자 있으면 '겹침'이 아니므로 뺀다.
- 임부금기: 남성이면 회색. 여성은 나이와 관계없이 다른 항목과 같은 기본 표시(12/21 결정).
- 특정연령대금기: DUR의 연령 금기는 소아·청소년 대상이라 성인(19세 이상)이면 회색.
- 노인주의: 65세 미만이면 회색, 65세 이상이면 문장이 없어도 "해당돼요"로 강조.
"""
from __future__ import annotations

DUP_TYPES = {"효능군중복", "DUPLICATE"}
NOTES = {
    "SEX": "남성이라 참고용으로 회색 표시",
    "AGE": "소아·청소년 대상 항목이라 성인에게는 참고용으로 회색 표시",
    "ELDER": "65세 이상 대상 항목이라 참고용으로 회색 표시",
}


def dup_seqs(dups: list[dict]) -> set[str]:
    """실제로 겹치는(같은 성분·같은 효능군) 약 품목들. 같은 처방 표시(SAMEDRUG)는 제외."""
    return {str(s) for d in dups if d.get("kind") in ("INGREDIENT", "EFFECT") for s in d.get("seqs") or []}


def _relevance(t: str | None, male: bool, age: int | None) -> tuple[str | None, str | None]:
    """(muted|applies|None, 이유 문구)."""
    if t in ("임부금기", "PREGNANCY") and male:
        return "muted", NOTES["SEX"]
    if age is None:
        return None, None
    if t in ("특정연령대금기", "AGE"):
        if age >= 19:
            return "muted", NOTES["AGE"]
        return "applies", f"만 {age}세라 이 나이에 해당할 수 있어요. 약사에게 꼭 확인하세요."
    if t in ("노인주의", "ELDERLY"):
        if age < 65:
            return "muted", NOTES["ELDER"]
        return "applies", f"만 {age}세라 65세 이상에 해당돼요. 약사에게 확인하고 복용하세요."
    return None, None


def adjust(items: list[dict], dups: list[dict], sex: str | None, age: int | None) -> None:
    overlap = dup_seqs(dups)
    male = str(sex or "").upper() in ("M", "MALE")
    for it in items:
        kept = []
        for d in it.get("dur_items") or []:
            t = d.get("type")
            if t in DUP_TYPES and str(it.get("item_seq")) not in overlap:
                continue
            kind, note = _relevance(t, male, age)
            if kind == "muted":
                d["muted"], d["mute_note"] = True, note
            elif kind == "plain":
                d["plain"], d["plain_note"] = True, note
            elif kind == "applies":  # 해당하면 DUR 문장이 없어도 따로 강조(12/17 한소망 69세)
                d["applies"], d["apply_note"] = True, note
            kept.append(d)
        it["dur_items"] = kept
        if not kept and it.get("dur_note") is None:
            it["dur_note"] = "이 약에 이어진 금기·주의 정보가 없어요. 안전하다는 뜻은 아니에요."
