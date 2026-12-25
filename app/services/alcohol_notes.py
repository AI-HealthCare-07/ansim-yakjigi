"""허가 문서에서 술(음주)에 관한 문장만 원문 그대로 골라낸다(12/24).

전에는 '일반적 주의' 항목에서만, 글자 '술'이 들어 있는지로 찾았다. 그래서
- 경고·금기·신중 투여·상호작용 항목의 술 문구를 놓쳤고(쎄레브렉스 '1. 경고', 지르텍 '하지 말 것'),
- '외과수술'이 든 문장을 술의 근거로 보여 주었다(피오메드).
이제 항목 제목과 관계없이 주의사항 전체에서 찾고, 수술·벤질알코올(첨가제)·알코올 솜 같은 말은 뺀다. 문장을 지어내지 않는다.
"""

import html
import re
import xml.etree.ElementTree as ET

from app.services.warning_split import _TABLE_RE, _clean

# '술'은 앞에 다른 글자가 붙지 않은 낱말일 때만(수술·시술·기술·입술 제외)
_SUL = r"(?<![가-힣])술(?=을|과|이나|은|이|에|도|\s*[,/·(]|\s+(?:마시|드시|한\s*잔)|\s*(?:마시|취)|$)"
_CHEM = r"벤질|이소프로필|아이소프로필|세틸|세토스테아릴|스테아릴|폴리비닐|메칠|메틸|아밀|변질|라놀린|아미노|무|비|당|지방|페닐에칠|트리클로로부틸|노닐|옥틸"
_ALC = rf"(?<!벤질)(?<![가-힣])(?:알코올|알콜)(?!\s*(?:솜|스왑|스폰지|티슈|패드|등으로\s*변질|탈수소효소|용액|성\s*(?:간|지방|경화|췌장|케톤|심근|신경)|금단|프리|기를|류\s*첨가))"
# 술을 '에탄올'로 적은 문서가 있다(리리카 '에탄올 및 로라제팜의 효과를 증강'). 생약 추출 용매('30%에탄올연조엑스')·소독·첨가제는 뺀다(12/25)
_ETH = r"(?<![%％])(?<![%％]\s)에탄올(?!\s*(?:연조|건조|추출|엑스|로\s*(?:소독|닦)|또는\s*요오드|내성|\(최대|[을를]\s*함유|이\s*(?:포함|함유)))"
DRINK_RE = re.compile(rf"{_SUL}|(?<!다)음주|주류(?!\s*독소)|{_ETH}|{_ALC}")
CHEM_RE = re.compile(rf"(?:{_CHEM})\s*(?:알코올|알콜)")
# 술 자체를 피하라는 말. '과량의 알코올과 함께 투여하지 않는다'처럼 함께 쓰지 말라는 말도 넣는다
_D = r"(?:(?<![가-힣])술|(?<!다)음주|주류|알코올|알콜)"
AVOID_DRINK_RE = re.compile(
    rf"{_D}[^.]{{0,40}}(?:피하|피해|피한|피할|삼가|금하|금지|금주|마시지|섭취하지|하지\s*(?:않|말|마)|투여하지|복용하지|병용하지|사용하지|안\s*된다|안\s*되)"
    rf"|(?:피하|삼가|금지)[^.]{{0,12}}{_D}")
# '흡수는 알코올의 영향을 받지 않는다'처럼 주의가 아니라 영향이 없었다는 말
NEUTRAL_RE = re.compile(r"영향을?\s*(?:받지|주지|미치지|증가시키지)|영향이?\s*없|상호\s*작용[은이]?\s*(?:없|발견되지|나타나지|관찰되지)|증강시키지|강화시키지|변화시키지|증가되지|변화가\s*없|연구되지|나타나지\s*않았")
PATIENT_RE = re.compile(r"중독|남용|탐닉|의존|과민|불내성")
MAX_LEN = 500
CUPS_RE = re.compile(r"(?:[0-9]+|한|두|세|네|석)\s*잔\s*(?:이상|초과)")


def is_drink(text: str) -> bool:
    t = CHEM_RE.sub("", text or "")
    return bool(DRINK_RE.search(t))


def kind_of(sentence: str) -> str:
    """AVOID(피하라) · CAUTION(주의) · PATIENT(알코올 중독 등 병력) · NEUTRAL(영향이 없었다는 자료)."""
    if NEUTRAL_RE.search(sentence) and not re.search(r"증가할|감소될|위험|주의|피하|피한|삼가|상의|보고되었", sentence):
        return "NEUTRAL"
    if AVOID_DRINK_RE.search(sentence) and not NEUTRAL_RE.search(sentence):
        return "AVOID"
    if PATIENT_RE.search(sentence):
        return "PATIENT"
    return "CAUTION"


ORDER = {"AVOID": 0, "CAUTION": 1, "PATIENT": 2, "NEUTRAL": 3}


def split_sentences(text: str) -> list[str]:
    """문단을 문장으로 나눈다. '1.5 mg'·'1) ' 같은 숫자 뒤의 점에서는 나누지 않는다."""
    return [x.strip() for x in re.split(r"(?<=[다요오음함것]\.)\s+", text or "") if x.strip()]


def from_text(text: str) -> list[str]:
    return [s for s in split_sentences(text) if is_drink(s) and len(s) <= MAX_LEN]


def from_nb(nb_xml: str | None) -> list[str]:
    """'사용상의 주의사항' XML 전체. 읽을 수 없으면 빈 목록."""
    if not nb_xml or not re.search(r"술|음주|주류|알코올|알콜|에탄올", nb_xml):
        return []
    try:
        root = ET.fromstring(nb_xml)
    except ET.ParseError:
        return []
    out = []
    for p in root.iter("PARAGRAPH"):
        raw = html.unescape("".join(p.itertext()))
        if not _TABLE_RE.search(raw):
            out += from_text(_clean(raw))
    return out


def notes(nb_xml: str | None, warnings: list[dict] | None = None) -> list[tuple[str, str]]:
    """[(종류, 원문 문장)] 피하라는 말 먼저, 같은 종류는 짧은 문장 먼저. 허가 문서 원본이 없으면 저장된 문장에서 찾는다."""
    sents = from_nb(nb_xml)
    for w in warnings or []:
        sents += from_text(_clean(w.get("sentence") or ""))
    uniq = {re.sub(r"[\s.]|^\W*\d+\)", "", s): s for s in reversed(sents)}
    return sorted(((kind_of(s), s) for s in uniq.values()), key=lambda x: (ORDER[x[0]], len(x[1])))


HEADS = {
    "AVOID": "술은 피하세요. 허가 문서에 술(알코올)을 함께 하지 말라는 문구가 있어요.",
    "CAUTION": "술에 관한 주의 문구가 있어요. 마시기 전에 약사에게 확인하세요.",
    "PATIENT": "술에 관한 주의 문구가 있어요. 마시기 전에 약사에게 확인하세요.",
    "NEUTRAL": "술에 관한 문구가 있지만 안전하다는 뜻은 아니에요. 약사에게 문의하세요.",
    None: "허가 문서에서 술에 관한 문구를 찾지 못했어요. 문구가 없다고 안전하다는 뜻은 아니에요. 약사에게 문의하세요.",
}


# 상담 첫 화면에 쓰는 짧은 말(12/25). 자세한 말(HEADS)과 원문은 펼쳐서 본다
SHORT = {
    "AVOID": "술은 피하세요.",
    "CAUTION": "술에 대한 주의 문구가 있어요. 약사에게 문의하세요.",
    "PATIENT": "술에 대한 주의 문구가 있어요. 약사에게 문의하세요.",
    "NEUTRAL": "술에 대한 문구가 있어요. 약사에게 문의하세요.",
    None: "술에 대한 문구를 찾지 못했어요. 안전하다는 뜻은 아니니 약사에게 문의하세요.",
}


def summary(nb_xml: str | None, warnings: list[dict] | None = None, limit: int = 3) -> dict:
    """화면과 상담이 함께 쓰는 결과: {kind, head, sentences(원문)}."""
    found = notes(nb_xml, warnings)
    kind = found[0][0] if found else None
    head = HEADS[kind]
    if any(CUPS_RE.search(s) for _, s in found[:limit]):  # '매일 세잔 이상'을 '두 잔까지는 괜찮다'로 읽지 않게 한다
        head += " 적힌 양보다 적게 마시면 안전하다는 뜻은 아니에요."
    return {"kind": kind, "head": head, "sentences": [s for _, s in found[:limit]]}
