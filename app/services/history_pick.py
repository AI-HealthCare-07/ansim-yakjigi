"""진료내역 PDF(심평원·건강보험공단·정부24 등)에서 안내할 약과 병명을 고르게 한다(12/27).

진료내역에는 조회한 기간의 모든 약과 진료가 들어 있다. 전부 안내하면 지금 먹지 않는 약으로 병용 금기·중복 안내가 나온다.
- 조제일과 투약일수로 '드실 날이 남은 약'을 계산해 미리 표시만 하고, 최종 선택은 이용자가 한다.
- 병명은 고른 약과 진료일·의료기관이 같은 진료에서 가져온다(화면에서 맞춘다). 다른 날의 병명은 이용자가 직접 고른다.
- 고르지 않은 약과 병명은 저장하지 않는다.
"""
from __future__ import annotations

import re
from datetime import date, timedelta

from app.services.dx_notes import TOP, clean_name

DATE_RE = re.compile(r"\d{4}-\d{2}-\d{2}$")


def _date(s) -> date | None:
    try:
        return date.fromisoformat(s) if DATE_RE.match(s or "") else None
    except ValueError:
        return None


def _serious(v: dict) -> bool:
    """예전에 앓았어도 약의 투여 금지와 직접 관련되는 병(뇌졸중·천식·녹내장·중증근무력증). 화면에서 접지 않고 물어본다."""
    code, name = (v.get("kcd_code") or "").replace(".", ""), clean_name(v)
    return any((code and re.match(c, code)) or (name and re.search(n, name)) for c, n, _ in TOP)


def _drop_pharmacy_copies(rx: list[dict]) -> list[dict]:
    """같은 날 병원 처방과 약국 조제가 따로 적힌 표: 병원 줄에 이미 있는 약은 약국 줄에서 뺀다."""
    out = []
    for g in rx:
        if "약국" in (g["clinic"] or ""):
            have = {d["name"] for o in rx if o is not g and o["date"] == g["date"] and "약국" not in (o["clinic"] or "") for d in o["drugs"]}
            g = dict(g, drugs=[d for d in g["drugs"] if d["name"] not in have])
        if g["drugs"]:
            out.append(g)
    return out


def _over(r: dict, today: date) -> bool:
    start = _date(r["date"])
    return bool(start and r.get("total_days") and start + timedelta(days=r["total_days"] - 1) < today)


def build_pick(parsed: dict, today: date) -> dict | None:
    """고르기 화면에 쓸 자료. 고를 것이 없으면(한 번의 처방이고 드실 날이 남음) None. id는 줄 번호라 같은 파일이면 늘 같다."""
    groups: dict[tuple, dict] = {}
    for i, r in enumerate(parsed["rows"]):
        g = groups.setdefault((r["date"] or "", r["clinic"] or ""), {"date": r["date"] if _date(r["date"]) else None, "clinic": r["clinic"] or None, "drugs": []})
        if any(d["name"] == r["name"] for d in g["drugs"]):  # 처방과 조제가 한 줄씩 적힌 같은 약
            continue
        start, days = _date(r["date"]), r.get("total_days")
        end = start + timedelta(days=days - 1) if start and days else None
        g["drugs"].append({"id": i, "name": r["name"], "times_per_day": r.get("times_per_day"), "total_days": days,
                           "end": end.isoformat() if end else None, "active": bool(end and end >= today)})
    rx = _drop_pharmacy_copies(sorted(groups.values(), key=lambda g: g["date"] or "", reverse=True))
    dx: dict[str, dict] = {}
    for i, v in enumerate(parsed.get("visits") or []):
        name = clean_name(v)
        e = dx.setdefault(v.get("kcd_code") or name, {"id": i, "kcd_code": v.get("kcd_code"), "name": v.get("kcd_name") or name, "count": 0, "last": None, "serious": _serious(v), "visits": []})
        e["count"] += 1
        e["last"] = max(e["last"] or "", v.get("date") or "") or None
        e["visits"].append({"date": v.get("date"), "clinic": v.get("clinic")})
    if len(rx) <= 1 and len(dx) <= 1 and all(d["active"] for g in rx for d in g["drugs"]):
        return None
    return {"rx": rx, "dx": sorted(dx.values(), key=lambda x: x["last"] or "", reverse=True)}


def apply_pick(parsed: dict, drug_ids: list[int], dx_ids: list[int], today: date) -> dict | None:
    """고른 줄만 남긴 약·병명·진료. 같은 약을 여러 날짜에서 골랐으면 가장 최근 처방을 쓴다. 번호가 틀리면 None.
    드실 날이 지난 약을 골랐으면 날수를 비운다(언제까지 드시는지 서류로 알 수 없다)."""
    rows, visits = parsed["rows"], parsed.get("visits") or []
    if any(not 0 <= i < len(rows) for i in drug_ids) or any(not 0 <= i < len(visits) for i in dx_ids):
        return None
    by: dict[str, dict] = {}
    for r in sorted((rows[i] for i in set(drug_ids)), key=lambda x: x["date"] or "", reverse=True):
        by.setdefault(r["name"], r)
    drugs = [{"name": r["name"], "edi_code": None, "dose_per_time": r["dose_per_time"], "dose_unit": r["dose_unit"],
              "times_per_day": r["times_per_day"], "total_days": None if _over(r, today) else r["total_days"], "timing": None, "date": r["date"] if _date(r["date"]) else None} for r in by.values()]
    keys = {visits[i].get("kcd_code") or clean_name(visits[i]) for i in dx_ids}
    kept = [v for v in visits if (v.get("kcd_code") or clean_name(v)) in keys]
    diagnoses, seen = [], set()
    for v in kept:
        k = v.get("kcd_code") or clean_name(v)
        if k not in seen:
            seen.add(k)
            diagnoses.append({"kcd_code": v.get("kcd_code"), "name": v.get("name"), "kcd_autocorrected": False})
    dates = [d for d in [r["date"] for r in by.values()] or [v.get("date") for v in kept] if _date(d)]
    return {"drugs": drugs, "diagnoses": diagnoses, "visits": kept, "visit_date": max(dates) if dates else None}
