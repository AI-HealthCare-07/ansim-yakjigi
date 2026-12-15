"""같은 처방의 서류인지 판단한다(중복 처방 경고에서 제외하기 위한 규칙).

1단계 서류 종류: 처방전·약봉투(약설명서 포함)에 같은 전문의약품이 있으면 같은 처방의 서류 후보로 본다.
2단계 처방일: 두 서류의 처방일(visit_date)이 같거나 SAME_RX_WINDOW_DAYS일 이내면 같은 처방으로 판정한다.
  병원명(hospital_name)은 앱이 저장하지 않으므로 쓰지 않는다. 처방일이 없으면 판정하지 않는다(UNKNOWN).
3단계 일반의약품·직접 추가한 약은 이 판단 대상이 아니다(기존처럼 경고).
4단계 날짜가 멀거나 판정할 수 없으면 기존처럼 중복 처방 확인 경고를 유지한다.
"""
from __future__ import annotations

from datetime import date

SAME_RX_WINDOW_DAYS = 7
RX_DOC_TYPES = {"PRESCRIPTION", "MED_BAG"}


def is_rx_drug(spclty: str | None) -> bool:
    """전문의약품인지('전문의약품'·'전문'). 비어 있거나 일반이면 False."""
    s = (spclty or "").strip()
    return s.startswith("전문")


def _as_date(v) -> date | None:
    if v is None:
        return None
    if isinstance(v, date):
        return v
    try:
        return date.fromisoformat(str(v)[:10])
    except ValueError:
        return None


def same_prescription(a: dict, b: dict, window_days: int = SAME_RX_WINDOW_DAYS) -> str:
    """두 서류 {doc_type, visit_date}가 같은 처방인지: SAME / DIFFERENT / UNKNOWN."""
    if a.get("doc_type") not in RX_DOC_TYPES or b.get("doc_type") not in RX_DOC_TYPES:
        return "UNKNOWN"
    da, db = _as_date(a.get("visit_date")), _as_date(b.get("visit_date"))
    if da is None or db is None:
        return "UNKNOWN"
    return "SAME" if abs((da - db).days) <= window_days else "DIFFERENT"
