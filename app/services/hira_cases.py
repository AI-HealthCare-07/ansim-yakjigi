"""심평원 공개 자료(항암 요법 공고·허가초과 인정·불승인, 일반약 허가초과 비급여 사례)를 처방 약과 견준다(2026-12-24).

승인 여부를 판정하지 않는다. 같은 암종·같은 조합(또는 같은 성분·같은 병명)의 사례가 자료에 있는지 찾아 원문을 돌려준다.
불승인 자료는 신청 당시 기준이고 대부분 날짜가 없다. 환자가 다니는 병원의 승인 여부는 자료에 없다.
"""
from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path

DATA = Path(__file__).resolve().parents[1] / "data/hira_approval.json"
SUPPORT = {"dexamethasone", "prednisolone", "methylprednisolone", "folinic acid"}  # 요법에 함께 적히는 보조 약
# 질병분류기호 앞자리 → 심평원 자료의 암종 표현
CANCER = [
    (("C34", "C33"), ("폐암",)), (("C16",), ("위암", "위 선암", "위 또는", "GIST")), (("C15",), ("식도",)), (("C75",), ("부갑상선",)), (("C73",), ("갑상선암",)),
    (("C25.4", "C7A"), ("신경내분비",)), (("C25",), ("췌장암",)), (("C22.0",), ("간암", "간세포")), (("C22.1", "C23", "C24"), ("담도", "담낭", "담관")), (("C18", "C19", "C20"), ("직결장", "대장암", "결장")),
    (("C50",), ("유방암",)), (("C56", "C57"), ("난소암", "ovarian")), (("C53",), ("자궁경부암",)), (("C54", "C55"), ("자궁암", "자궁내막")), (("C64",), ("신장암", "신세포")), (("C65", "C66", "C67", "C68"), ("요로상피", "방광암")),
    (("C61",), ("전립선암",)), (("C0", "C10", "C11", "C12", "C13", "C14", "C30", "C31", "C32"), ("두경부암",)), (("C43",), ("흑색종",)), (("C44",), ("피부암",)), (("C40", "C41"), ("골암", "골육종")),
    (("C70", "C71", "C72"), ("중추신경계", "CNS", "뇌종양", "교종", "교모")), (("C47", "C48", "C49", "D48.1"), ("연조직육종", "연부조직육종")), (("C82", "C83", "C84", "C85", "C86", "C88"), ("비호지킨", "lymphoma", "림프종")), (("C81",), ("호지킨",)),
    (("C90",), ("다발골수종",)), (("C92.0", "C92.5"), ("급성골수성",)), (("C92.1",), ("만성골수성",)), (("C91.0",), ("급성림프모구", "ALL")), (("C91.1",), ("만성림프구성", "만성 림프구성")), (("D46",), ("골수형성이상",)), (("C96", "D76"), ("조직구증",)), (("C37",), ("흉선",)),
]


@lru_cache(maxsize=1)
def _data() -> dict:
    try:
        return json.loads(DATA.read_text(encoding="utf-8"))
    except (OSError, ValueError):  # 자료가 없으면 사례 없이 기존 안내만 한다
        return {"seq_ingr": {}, "regimens": [], "general": {}, "anticancer": [], "severe": [], "source": {}}


@lru_cache(maxsize=1)
def _sets() -> tuple[frozenset, frozenset, dict]:
    d = _data()
    by: dict[frozenset, list] = {}
    for r in d["regimens"]:
        for c in r["c"]:
            by.setdefault(frozenset(c), []).append(r)
    return frozenset(d["anticancer"]), frozenset(d["severe"]), by


def is_anticancer_seq(item_seq) -> bool:
    """허가 자료에 분류 코드(ATC)가 없는 항암제(예: 오시머티닙 복제약)."""
    return str(item_seq) in _sets()[0]


def is_severe_seq(item_seq) -> bool:
    """먹는 면역억제제(장기이식·류마티스관절염 등 중증질환 약제)."""
    return str(item_seq) in _sets()[1]


def ingredients(item_seq) -> list[str]:
    return _data()["seq_ingr"].get(str(item_seq)) or []


def _words(codes: list[str]) -> tuple[str, ...]:
    out: list[str] = []
    for code in codes:
        for pre, ws in CANCER:
            if str(code or "").upper().startswith(pre):
                out += [w for w in ws if w not in out]
                break
    return tuple(out)


def _same(r: dict, words: tuple[str, ...]) -> bool:
    text = f"{r['d']} {r['n']} {r['t']}" if r["k"] != "NOTICE" or not r["d"] else r["d"]
    if "부갑상선" not in words:
        text = text.replace("부갑상선", "")
    if "호지킨" in words and "비호지킨" not in words:
        text = text.replace("비호지킨", "")
    return any(w.lower() in text.lower() for w in words)


def _case(r: dict, rx_date: str | None) -> dict:
    d = _data()
    out = {"kind": r["k"], "source": d["source"].get(r["k"], ""), "no": str(r["no"]), "disease": r["d"], "regimen": r["n"], "target": r["t"], "line": r["l"], "reason": r["w"], "effective": r["e"]}
    if r["e"] and rx_date:
        out["before_notice"] = str(rx_date)[:10] < r["e"]
    return out


def regimen_cases(items: list[dict], codes: list[str], rx_date: str | None = None) -> dict | None:
    """처방 약 전체의 성분 조합을 항암 요법 자료와 견준다. 항암제가 없으면 None.
    반환: {drugs, combo, cases(같은 암종), other(다른 암종에만 있음), known_cancer}"""
    anti = [it for it in items if it.get("anticancer")]
    if not anti:
        return None
    key: set[str] = set()
    used = []
    for it in items:
        ing = ingredients(it.get("item_seq"))
        if it.get("anticancer") and not ing:
            return None  # 성분을 모르면 견주지 않는다
        if it.get("anticancer") or set(ing) & SUPPORT:
            key |= set(ing)
            used.append(it["item_name"])
    by = _sets()[2]
    rows = by.get(frozenset(key)) or []
    if not rows and key & SUPPORT and len(key - SUPPORT) >= 1:  # 스테로이드는 다른 이유로 함께 처방됐을 수 있다
        used = [it["item_name"] for it in anti]
        key -= SUPPORT
        rows = by.get(frozenset(key)) or []
    words = _words(codes)
    same = [r for r in rows if words and _same(r, words)]
    order = {"NO": 0, "NOTICE": 1, "OK": 2}
    pick: list[dict] = []
    for k in order:  # 종류마다 두 건까지만 보여 준다
        pick += [r for r in same if r["k"] == k][:2]
    return {"drugs": used, "combo": len(key) > 1, "cases": [_case(r, rx_date) for r in pick], "kinds": sorted({r["k"] for r in same}, key=order.get),
            "other": bool(rows) and not same, "known_cancer": bool(words)}


def general_cases(item_seq, terms: list[str]) -> list[dict]:
    """일반약: 같은 성분의 허가초과 비급여 사례 가운데 서류의 병명이 대상 환자 글에 있는 것만(종류마다 1건)."""
    out, seen = [], set()
    for ing in ingredients(item_seq):
        for r in _data()["general"].get(ing) or []:
            t = re.sub(r"\s+", "", r["t"])
            if r["k"] not in seen and any(len(x) >= 2 and x in t for x in terms):
                seen.add(r["k"])
                out.append({"kind": r["k"], "source": _data()["source"].get("GEN", ""), "no": r["no"], "year": r["y"], "target": r["t"], "reason": r["w"] if r["k"] == "NO" else "", "result": r["r"]})
    return out
