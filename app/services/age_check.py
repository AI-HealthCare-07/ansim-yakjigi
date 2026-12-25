"""19세 미만 환자의 약이 그 나이에 허가된 약인지 확인을 안내한다(2026-12-25). 판정하지 않고 허가 문서에 적힌 나이만 견준다.

1) 허가 효능에 나이가 있으면 그것만 본다: '만 12세 이상'이면 12세부터, '소아'가 함께 적혀 있으면 안내하지 않는다.
2) 허가 효능에 '성인'만 있으면 안내한다.
3) 허가 효능에 나이가 없으면 주의사항에서 '소아(또는 ○세 미만)에 대한 안전성·유효성이 확립되지 않았다'는 문장을 찾는다.
"""
from __future__ import annotations

import html
import re
import xml.etree.ElementTree as ET

ADULT_AGE = 19
_FROM = re.compile(r"(?:만\s*)?(\d{1,2})\s*세\s*(?:이상|부터|초과)|(?:만\s*)?(\d{1,2})\s*(?:세)?\s*[~∼-]\s*\d{1,2}\s*세")
_MONTH = re.compile(r"\d{1,2}\s*개월\s*(?:이상|부터)|체중\s*\d+\s*(?:kg|킬로그램)\s*(?:이상|을\s*초과)")
_CHILD = re.compile(r"소아|어린이|청소년|영아|유아|신생아|연령군")
_UNDER = re.compile(r"(?:만\s*)?(\d{1,2})\s*세\s*(?:미만|이하)")
_UNSAFE = re.compile(r"(?:안전성|유효성)[^.]{0,40}(?:확립(?:되어\s*있지|되지|된\s*바)|입증되지|평가되지|연구되지)|(?:투여|복용|사용)하지\s*(?:않|말|마)|권장(?:되지|하지)\s*않|사용\s*경험이\s*(?:없|적)|금기")
_SKIP = re.compile(r"개월|생후|주령|저체중|제외한|외의|외에는|\d+\s*일\s*(?:이상|간)|과량|임부|수유|보호자|손이\s*닿")
TITLE = "나이를 확인할 약"


def _texts(xml: str | None) -> list[str]:
    if not xml:
        return []
    try:
        root = ET.fromstring(xml)
    except ET.ParseError:
        return []
    out = []
    for art in root.iter("ARTICLE"):
        t = html.unescape(art.get("title") or "")
        if t:
            out.append(re.sub(r"\s+", " ", t))
        out += [re.sub(r"\s+", " ", html.unescape("".join(p.itertext()))).strip() for p in art.iter("PARAGRAPH")]
    return [x for x in out if x]


def _child_ok(text: str, age: int) -> bool | None:
    """효능 글만으로 이 나이에 허가된 약인지. 나이가 적혀 있지 않으면 None."""
    ages = [int(a or b) for a, b in _FROM.findall(text)]
    if ages and min(ages) <= age:
        return True
    if _CHILD.search(text) or _MONTH.search(text):
        return True if not ages else min(ages) <= age
    if ages:
        return False
    return False if "성인" in text else None


def _unsafe_sentence(nb_xml: str | None, age: int) -> str | None:
    for t in _texts(nb_xml):
        for s in re.split(r"(?<=다)\.\s*|(?=(?:^|\s)\d{1,2}\s*\)\s)", t):
            s = (s or "").strip()
            if not (8 <= len(s) <= 300) or not _UNSAFE.search(s) or _SKIP.search(s):
                continue
            under = [int(x) for x in _UNDER.findall(s)]
            if under:
                if age < max(under) and re.search(r"소아|어린이|청소년|환자|안전성|유효성", s):
                    return s
                continue
            if (re.search(r"소아(?!마비)|어린이", s) and age < 15) or "청소년" in s:
                return s
    return None


def check(item_name: str, ee_text: str, nb_xml: str | None, age: int | None, found: list[str] | None = None) -> dict | None:
    """안내가 필요하면 {drug, basis, text}. basis: EFFICACY(효능의 나이) / CAUTION(주의사항)."""
    if age is None or age >= ADULT_AGE:
        return None
    ok = None
    for text in (" ".join(found or []), ee_text or ""):  # 이 병에 관한 문장을 먼저, 없으면 효능 전체
        if text.strip():
            ok = _child_ok(text, age)
            if ok is not None:
                if ok:
                    return None
                s = next((x.strip() for x in re.split(r"\n+|(?<=다)\.\s", text) if "성인" in x or _FROM.search(x)), text)
                return {"drug": item_name, "basis": "EFFICACY", "text": s[:300]}
    s = _unsafe_sentence(nb_xml, age)
    return {"drug": item_name, "basis": "CAUTION", "text": s} if s else None


def note(hits: list[dict], birth_year: int, stop: str) -> dict:
    """안내서의 허가·승인 확인 칸에 넣을 안내."""
    names = [h["drug"] for h in hits]
    why = "허가된 효능에 적힌 나이와 환자의 나이가 달라요." if all(h["basis"] == "EFFICACY" for h in hits) else "허가 문서에 어린이·청소년에게 쓸 때 주의하라는 내용이 있어요."
    return {"category": "AGE", "title": TITLE, "drugs": names, "age_evidence": hits,
            "text": f"환자는 {birth_year}년생이에요. {why} 어린이 치료에는 의사가 필요하다고 판단해 처방하는 경우도 있어요. 이 나이에 써도 되는 약인지, 용량이 맞는지 병원에 확인하세요. {stop}"}
