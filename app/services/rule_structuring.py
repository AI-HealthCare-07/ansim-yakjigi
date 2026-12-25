"""DOC-003 대안: 가린 OCR 글자를 AI 없이 규칙으로 처방 항목에 옮긴다(2026-12-15 시제품).

목적: 이용자 서류 글자를 외부 AI로 보내지 않고 서버 안에서 처리한다.
- 결과 형식은 AI 경로(structuring.StructuredDoc)와 같다. 약 이름은 이후 matching 단계가 약 DB와 대조한다.
- 문서에 적힌 것만 옮긴다. 못 읽은 칸은 비우고 unclear에 남겨, 확인·수정 화면에서 이용자가 고치게 한다.
- 표가 줄 단위로 흩어진 경우(약 이름 다음 줄에 1회량·횟수·일수)와 한 줄에 모두 있는 경우를 함께 처리한다.
"""

from __future__ import annotations

import re
from datetime import date

from app.services.structuring import Diagnosis, DrugItem, StructuredDoc

FORM = r"(?:정|캡슐|캅셀|시럽|현탁액|액|산|과립|주|연고|크림|겔|패치|패취|좌제|점안액|흡입제|트로키|필름|서방정)"
UNIT = r"(?:정|캡슐|포|mL|ml|ML|cc|T|C|g|방울|매|개|스푼|앰플)"
NAME_RE = re.compile(
    rf"[가-힣A-Za-z][가-힣A-Za-z0-9.\-/·\s]*?{FORM}(?:[\s\d.,/]*(?:mg|밀리그램|밀리그람|mcg|마이크로그램|g|그램|ml|mL|%|IU))*"
)
HEADER = re.compile(
    r"처방|명칭|약이름|약 이름|1회량|투약량|횟수|일수|복용법|용법|주의|가상|성명|생년|환자|진료|교부|조제|의료기관|약국|전화|TEL|FAX|면허|서명|본인부담|급여|합계|금액|영수"
)
DOSE_RE = re.compile(rf"^\s*(\d+(?:\.\d+)?|1/2|½)\s*({UNIT})?\s*$")
TIMES_RE = re.compile(r"(?:1일|하루|일)\s*(\d)\s*[회번]|^\s*(\d)\s*회\s*$")
DAYS_RE = re.compile(r"(\d{1,3})\s*일(?:분)?(?!\s*\d*\s*회)")
INLINE_RE = re.compile(
    rf"(\d+(?:\.\d+)?|1/2|½)\s*({UNIT})\s*(?:,|\s)*(?:1일|하루)\s*(\d)\s*회\s*(?:,|\s)*(\d{{1,3}})\s*일"
)
# 약봉투의 효능·주의 문장은 약 이름이 아니다(12/16 데모 사진: "기침을 줄이는 약", "[에페리손정 50mg] 졸음…", "약은 정해진 시간에…")
SENTENCE_RE = re.compile(
    r"^\s*\[|^\s*주의|세요(?!정)|십시오|니다(?![졸가-힣])|습니다|드시고|드실|보관|(?:는|은|을|를|ㄴ)\s*약(?![가-힣])|약은|이\s*약"
)
# 문장 중간에 붙은 "1정,하루2회" (예: "콧물을 줄이는 약1정,하루2회")
DOSE_TIMES_RE = re.compile(rf"(\d+(?:\.\d+)?|1/2|½)\s*({UNIT})\s*[,|·]?\s*(?:1일|하루)\s*(\d)\s*회")
# 약봉투 한 줄 형식: "1회1정·하루1번·30일분" (12/16 tune 200: 약봉투 374개 약 모두 이 형식)
BAG_RE = re.compile(
    rf"^\s*1\s*회\s*(\d+(?:\.\d+)?|1/2|½)\s*({UNIT})\s*[·,:\-\s]*(?:하루|1일)\s*(\d)\s*[회번](?:\s*[·,:\-\s]*(\d{{1,3}})\s*일)?"
)
BAG_LINE = re.compile(r"^\s*1\s*회\s*\d|하루\s*\d\s*번|\d\s*일분")
NUMS3_RE = re.compile(r"^\s*(\d+(?:\.\d+)?)\s+(\d)\s+(\d{1,3})\s*$")
EDI_RE = re.compile(r"(?<!\d)(\d{9})(?!\d)")
TIMING_RE = re.compile(
    r"((?:(?:아침|점심|저녁)[,\s·]*)*(?:식[전후]\s*\d+\s*(?:분|시간)|식[전후]|식사\s*직후|식간)|취침\s*전|공복|필요\s*시|필요할\s*때|아침|점심|저녁)"
)
DATE_RE = re.compile(r"(20\d{2})\s*[-./년]\s*(\d{1,2})\s*[-./월]\s*(\d{1,2})")
DATE_KEY = re.compile(r"진료일|처방일|교부일|조제일|발행일|교부\s*연월일")
KCD_RE = re.compile(r"(?<![A-Za-z0-9])([A-Z])\s?(\d{2})(?:\.?(\d{1,3}))?(?![0-9])")
DX_KEY = re.compile(r"상병|질병|진단|병명|분류기호|코드")


def _clean(line: str) -> str:
    """약봉투 복용 줄에서 자주 보이는 OCR 오인식만 고친다(캡슬→캡슐, 학루→하루, 1피→1회 등)."""
    t = re.sub(r"캡슬|캡술|캅셀|컵슬|램슬|립슬", "캡슐", line)
    if re.match(r"^\s*1\s*[회피]\s*\d", t):
        t = re.sub(r"^(\s*1\s*)피", r"\1회", t)
        t = re.sub(r"^(\s*1\s*회\s*\d+\s*)[청형]", r"\1정", t)
        t = re.sub(r"(?:학루|아루|하부|이루|해류|매류|테류)(\s*\d)", r"하루\1", t)
        t = re.sub(r"(하루\s*\d\s*)[반빈인]", r"\1번", t)
        t = re.sub(r"(\d\s*)(?:월문|일교|일문)", r"\1일분", t)
    return t


def _num(s: str) -> float:
    return 0.5 if s in ("1/2", "½") else float(s)


def _is_name(line: str) -> bool:
    t = line.strip()
    if len(t) < 3 or DOSE_RE.match(t) or TIMES_RE.search(t) and len(t) < 8:
        return False
    if BAG_LINE.search(t) or re.match(r"\s*복용\s*[:：]", t):
        return False
    if SENTENCE_RE.search(t):
        return False
    if HEADER.search(t) and not re.search(r"\(.*[가-힣].*\)", t):
        return False
    m = NAME_RE.search(t)
    return bool(m) and len(re.sub(r"[\s\d.]", "", m.group(0))) >= 2


def _date(lines: list[str]) -> date | None:
    cands = []
    for i, ln in enumerate(lines):
        for m in DATE_RE.finditer(ln):
            try:
                d = date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
            except ValueError:
                continue
            near = DATE_KEY.search(ln) or (i > 0 and DATE_KEY.search(lines[i - 1]))
            cands.append((0 if near else 1, i, d))
    return min(cands)[2] if cands else None


def _diagnoses(lines: list[str]) -> list[Diagnosis]:
    out, seen = [], set()
    for i, ln in enumerate(lines):
        ln = re.sub(r"\[([1l|])(\d{2}(?:\.\d{1,3})?)\]", r"[I\2]", ln)  # OCR이 I를 1로 읽은 경우
        ln = re.sub(r"\[0(\d{2}(?:\.\d{1,3})?)\]", r"[O\1]", ln)
        if DX_KEY.search(ln) and (KCD_RE.search(ln) or re.search(r"[1l|]\d{2}(?:\.\d)?\s*(?:,|$)", ln)):  # 12/23: 모든 코드가 숫자로 읽힌 줄("질병분류기호 150.9, 110")도 고친다. "질병분류기호J00,110": 다른 코드와 쉼표로 이어진 110은 I10(OCR이 I를 1로 읽음, 12/17)
            ln = re.sub(r"(?<=[,\s])[1lI|](\d{2}(?:\.\d{1,3})?)(?=\s*(?:,|$))", r"I\1", ln)
            # "질병분류기호110,E78.5": 칸 이름에 바로 붙은 첫 코드(12/22 가상 이용자 시험 P01·P37·P41·P45)
            ln = re.sub(r"(?<=[가-힣:：])\s*[1l|](\d{2}(?:\.\d{1,3})?)(?=\s*(?:,|$))", r" I\1", ln)
            ln = re.sub(r"(?<=[,\s])0(\d{2}(?:\.\d{1,3})?)(?=\s*(?:,|$))", r"O\1", ln)
        if i > 0 and re.search(r"상병\s*코드|분류\s*기호", lines[i - 1]):  # 칸 아래 줄에 코드만 있을 때: "110" -> I10
            ln = re.sub(r"^\s*[1lI|](\d{2}(?:\.\d{1,3})?)\s*$", r"I\1", ln)
            ln = re.sub(r"^\s*0(\d{2}(?:\.\d{1,3})?)\s*$", r"O\1", ln)
        if not (DX_KEY.search(ln) or (i > 0 and DX_KEY.search(lines[i - 1])) or ln.lstrip().startswith(("[", "("))):
            continue
        for m in KCD_RE.finditer(ln):
            code = m.group(1) + m.group(2) + (("." + m.group(3)) if m.group(3) else "")
            if code in seen:
                continue
            seen.add(code)
            rest = ln[m.end() :].strip(" ]):·-")
            name = re.sub(r"^[\]\)\s:]+", "", rest).strip() or None
            if not (name and re.search(r"[가-힣]", name)):  # 같은 줄에 병명이 없으면 "병명" 칸 아래 줄을 쓴다
                j = next(
                    (k for k, x in enumerate(lines[:-1]) if re.fullmatch(r"\s*(?:병명|상병명|진단명)\s*", x)), None
                )
                name = (
                    lines[j + 1].strip()
                    if j is not None and re.search(r"[가-힣]", lines[j + 1]) and not DX_KEY.search(lines[j + 1])
                    else None
                )
            out.append(Diagnosis(kcd_code=code, name=name))
    return out


def _put(item: dict, **kw) -> None:
    for k, v in kw.items():
        item.setdefault(k, v)


def _fill_line_formats(item: dict, text: str) -> bool:
    """한 줄에 여러 칸이 함께 적힌 형식. True면 이 줄은 더 볼 것이 없다."""
    if m := BAG_RE.match(text):
        _put(item, dose_per_time=_num(m.group(1)), dose_unit=m.group(2), times_per_day=int(m.group(3)))
        if m.group(4):
            _put(item, total_days=int(m.group(4)))
        return True
    if m := INLINE_RE.search(text):
        _put(item, dose_per_time=_num(m.group(1)), dose_unit=m.group(2))
        _put(item, times_per_day=int(m.group(3)), total_days=int(m.group(4)))
    if m := DOSE_TIMES_RE.search(text):
        _put(item, dose_per_time=_num(m.group(1)), dose_unit=m.group(2), times_per_day=int(m.group(3)))
    if m := NUMS3_RE.match(text):
        _put(item, dose_per_time=float(m.group(1)), times_per_day=int(m.group(2)), total_days=int(m.group(3)))
        return True
    return False


def _fill_cells(item: dict, text: str) -> None:
    """칸마다 줄이 나뉜 형식: "1정", "2회", "7일", "아침 식후"."""
    m = DOSE_RE.match(text)
    if m and "dose_per_time" not in item:
        item["dose_per_time"] = _num(m.group(1))
        if m.group(2):
            item["dose_unit"] = m.group(2)
        return
    m = TIMES_RE.search(text)
    if m and "times_per_day" not in item:
        item["times_per_day"] = int(m.group(1) or m.group(2))
    m = DAYS_RE.search(text)
    if m and "total_days" not in item and not TABLE_END.search(text) and not TIMES_RE.fullmatch(text.strip()):
        item["total_days"] = int(m.group(1))
    m = re.match(rf"^\s*(\d+(?:\.\d+)?)\s*({UNIT})", text)
    if m and "dose_per_time" not in item:
        item["dose_per_time"] = _num(m.group(1))
        item["dose_unit"] = m.group(2)
    t = TIMING_RE.search(text)
    if t and "timing" not in item:
        item["timing"] = t.group(1)


def _fill(item: dict, text: str) -> None:
    if not _fill_line_formats(item, text):
        _fill_cells(item, text)


TABLE_END = re.compile(r"사용\s*기간|교부일로부터|조제\s*시|특이\s*사항")
CELL_DOSE = re.compile(r"^\s*(\d+(?:\.\d+)?|1/2|½)\s*([^\d\s회일]{0,3})\s*$")
CELL_TIMES = re.compile(r"^\s*(\d)\s*회\s*$")
CELL_DAYS = re.compile(r"^\s*(\d{1,3})\s*일\s*$")


def _table_cells(lines: list[str]) -> tuple[list, list, list, list]:
    names: list[str] = []
    dose: list[tuple] = []
    times: list[int] = []
    days: list[int] = []
    for ln in lines:
        if TABLE_END.search(ln):
            break
        is_name = _is_name(ln)
        if HEADER.search(ln) and not is_name:
            continue
        if is_name:
            nm, glued = _strip_dose(_split_name(ln)[0])
            names.append(nm)
            if glued:
                dose.append(glued)
        elif m := CELL_TIMES.match(ln):
            times.append(int(m.group(1)))
        elif m := CELL_DAYS.match(ln):
            days.append(int(m.group(1)))
        elif m := CELL_DOSE.match(ln):
            dose.append((_num(m.group(1)), m.group(2) if re.fullmatch(UNIT, m.group(2) or "") else None))
    return names, dose, times, days


# 처방전 표에서 칸 간격이 좁으면 1회 투약량이 이름 끝에 붙어 읽힌다: "탑스타틴정5밀리그램(로수바스타틴칼슘)1정" (12/22 가상 이용자 시험 P01·P27·P47)
GLUED_DOSE = re.compile(rf"(?<=[)\]가-힣])\s*(\d+(?:\.\d+)?|1/2|½)\s*({UNIT})\s*$")


# 12/23 시험: 숫자 '1'을 못 읽어 괄호 뒤에 단위만 붙은 경우('…(실데나필시트르산염)정', '…(다브라페닙메실산염)캡슐')
GLUED_UNIT = re.compile(r"(?<=[)\]])\s*(정|캡슐)\s*$")


def _strip_dose(name: str) -> tuple[str, tuple | None]:
    """이름 끝에 붙은 '1정'·'1캡슐'·'5mL'를 떼어 (이름, (양, 단위))로 돌려준다. 없으면 (이름, None).
    괄호 뒤에 단위만 붙어 있으면 단위만 떼고 양은 비워 둔다(사용자가 확인)."""
    t = name.strip()
    m = GLUED_DOSE.search(t)
    if m and re.search(FORM, t[: m.start()]):  # 앞부분이 약 이름(제형 포함)일 때만 뗀다
        return t[: m.start()].strip(), (_num(m.group(1)), m.group(2))
    u = GLUED_UNIT.search(t)
    if u and re.search(FORM, t[: u.start()]):
        return t[: u.start()].strip(), None
    return t, None


def _new_item(name: str) -> dict:
    name, glued = _strip_dose(name)
    edi = EDI_RE.search(name)
    item = {"name": EDI_RE.sub("", name).strip(" ,"), "edi_code": edi.group(1) if edi else None}
    if glued:
        item["dose_per_time"], item["dose_unit"] = glued
    return item


def _table_by_order(lines: list[str]) -> list[dict] | None:
    """처방전 표: OCR이 칸 순서를 섞어 읽어도 약 이름·1회량·횟수·일수가 같은 수만큼 있으면 위에서부터 차례로 짝짓는다.
    수가 하나라도 다르면 None을 돌려 기존 방식(바로 아래 줄 채우기)을 쓴다."""
    start = next((i for i, x in enumerate(lines) if re.search(r"용법", x) and not _is_name(x)), None)
    if start is None:
        return None
    names, dose, times, days = _table_cells(lines[start + 1 :])
    if not names or not (len(names) == len(dose) == len(times) == len(days)):
        return None
    out = []
    for n, (d, u), t, dy in zip(names, dose, times, days, strict=True):
        out.append({**_new_item(n), "dose_per_time": d, "dose_unit": u, "times_per_day": t, "total_days": dy})
    return out


def _split_name(line: str) -> tuple[str, str]:
    """약 이름 뒤에 같은 줄로 붙은 '1정 하루 2회 7일' 부분을 떼어 낸다."""
    m = re.search(rf"\s(\d+(?:\.\d+)?|1/2)\s*{UNIT}\s*(?:,|\s)*(?:1일|하루|\d\s*회)", line)
    return (line[: m.start()].strip(), line[m.start() :]) if m else (line.strip(), "")


def _collect_items(lines: list[str]) -> tuple[list[dict], str | None]:
    items: list[dict] = []
    common_timing = None
    for ln in lines:
        if _is_name(ln):
            name, rest = _split_name(ln)
            items.append(_new_item(name))
            if rest:
                _fill(items[-1], rest)
        elif items and re.match(r"\s*복용\s*[:：]", ln):  # 약봉투: 약마다 "복용:아침 식후"
            items[-1].setdefault("timing", ln.split(":", 1)[-1].split("：", 1)[-1].strip())
        elif re.search(r"복용법|용법", ln):
            t = TIMING_RE.search(ln)
            common_timing = common_timing or (ln.split(":", 1)[-1].strip() if t else None)
        elif items:
            for part in re.split(r"\s{2,}", ln):
                _fill(items[-1], part)
            _fill(items[-1], ln)
    return items, common_timing


FIELD_LABEL = {"dose_per_time": "1회량", "times_per_day": "횟수", "total_days": "일수"}


def _to_drugs(items: list[dict], common_timing: str | None) -> tuple[list[DrugItem], list[str]]:
    unclear, drugs = [], []
    for it in items:
        if common_timing and "timing" not in it:
            it["timing"] = common_timing
        miss = [lab for k, lab in FIELD_LABEL.items() if it.get(k) is None]
        if miss:
            unclear.append(f"{it['name']}: " + "·".join(miss) + " 확인 필요")
        drugs.append(DrugItem(**{k: it.get(k) for k in DrugItem.model_fields}))
    if not drugs:
        unclear.append("약 이름을 찾지 못했어요. 직접 입력해 주세요.")
    return drugs, unclear


def structure_rules(lines: list[str]) -> StructuredDoc:
    lines = [_clean(ln) for ln in lines if ln and ln.strip()]
    kind = "MED_BAG" if any(re.search(r"약\s*봉투|복약\s*안내|조제\s*약사", ln) for ln in lines) else "PRESCRIPTION"
    items, common_timing = _collect_items(lines)
    if kind == "PRESCRIPTION" and (ordered := _table_by_order(lines)):
        if len(items) == len(ordered):
            for o, it in zip(ordered, items, strict=True):
                if it.get("timing"):
                    o["timing"] = it["timing"]
        items = ordered
    drugs, unclear = _to_drugs(items, common_timing)
    return StructuredDoc(
        doc_kind=kind, visit_date=_date(lines), drugs=drugs, diagnoses=_diagnoses(lines), unclear=unclear
    )
