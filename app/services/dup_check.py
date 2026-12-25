"""같은 성분·같은 효능군 약 찾기. 공식 데이터에 올라 있는 것만 돌려주고, 이름이나 성분을 추정하지 않는다.

- 같은 성분: 심평원 주성분코드(v_item_ingredients)가 같은 서로 다른 품목
- 같은 효능군: 식약처 DUR '효능군중복'(dur_api_items)의 효능군이 같은 서로 다른 품목
데이터가 없으면 빈 목록을 돌려준다(없다고 안전하다는 뜻은 아니다).
"""
from __future__ import annotations

import logging
import re

log = logging.getLogger(__name__)

SQL_EFFECT = ("SELECT item_seq, effect_name FROM dur_api_items WHERE dur_type = '효능군중복' "
              "AND item_seq = ANY($1::text[]) AND effect_name IS NOT NULL AND effect_name <> ''")
# 품목번호로 등록되지 않은 새 품목은 같은 성분(식약처 주성분 코드)의 효능군을 쓴다(12/25: 란사톤캡슐이 빠져 위산분비억제제 중복을 놓침)
# 허가 문서는 '란소프라졸과립'처럼 원료의 모양까지 적고 M코드도 달라, 코드가 같거나 모양을 뗀 성분 이름이 같으면 같은 성분으로 본다
_BASE = r"regexp_replace(%s, '^\[M[0-9]+\]|(장용성?|제피|서방성?|코팅|분무건조)?(과립|펠렛|펠릿|분산체|고체분산체|미분화|분말).*$|[(].*$|\s.*$', '', 'g')"
SQL_EFFECT_INGR = rf"""SELECT DISTINCT p.item_seq::text AS item_seq, a.effect_name
  FROM medicine_permit_detail p
  JOIN dur_api_items a ON (substring(a.main_ingr from '\[(M[0-9]+)\]') = substring(p.main_item_ingr from '\[(M[0-9]+)\]')
                           OR ({_BASE % 'a.main_ingr'} = {_BASE % 'p.main_item_ingr'} AND length({_BASE % 'p.main_item_ingr'}) >= 3))
 WHERE p.item_seq::text = ANY($1::text[]) AND p.main_item_ingr NOT LIKE '%|%' AND a.main_ingr NOT LIKE '%|%' AND a.main_ingr NOT LIKE '%/%'
   AND a.dur_type = '효능군중복' AND a.effect_name IS NOT NULL AND a.effect_name <> ''"""
SQL_INGR = ("SELECT item_seq::text AS item_seq, main_ingredient_code FROM v_item_ingredients "
            "WHERE item_seq::text = ANY($1::text[])")


SQL_PERMIT_INGR = ("SELECT item_seq::text AS item_seq, main_item_ingr FROM medicine_permit_detail "
                   "WHERE item_seq::text = ANY($1::text[]) AND main_item_ingr IS NOT NULL")
M_RE = re.compile(r"\[(M\d+)\]([^|\[]+)")


def group_dups(effect_rows: list[dict], ingr_rows: list[dict], permit_rows: list[dict] | None = None) -> list[dict]:
    """[{kind: INGREDIENT|EFFECT, label, source, seqs}]. 같은 약 묶음이 두 근거로 나오면 성분 쪽만 남긴다.
    permit_rows: 식약처 허가정보 주성분 '[M코드]성분명|…'. 복합제는 성분 하나만 겹쳐도 같은 성분으로 본다."""
    out, taken = [], set()
    by_m: dict[str, tuple[str, set]] = {}
    for r in permit_rows or []:
        for code, nm in M_RE.findall(r.get("main_item_ingr") or ""):
            base = (nm.strip().split() or [""])[0]  # "아세트아미노펜 과립"처럼 공백 뒤에 붙은 제형 표시는 뺀다. 코드가 달라도 성분 이름이 같으면 같은 성분
            if base:
                by_m.setdefault(base, (base, set()))[1].add(str(r["item_seq"]))
    for code, (nm, s) in sorted(by_m.items()):
        if len(s) >= 2:
            taken.add(frozenset(s))
            out.append({"kind": "INGREDIENT", "label": nm, "source": "MFDS", "seqs": sorted(s)})
    by_code: dict[str, set] = {}
    for r in ingr_rows:
        if r.get("main_ingredient_code"):
            by_code.setdefault(r["main_ingredient_code"], set()).add(str(r["item_seq"]))
    for code, s in sorted(by_code.items()):
        if len(s) >= 2 and frozenset(s) not in taken:
            taken.add(frozenset(s))
            out.append({"kind": "INGREDIENT", "label": None, "source": "HIRA", "seqs": sorted(s)})
    by_eff: dict[str, set] = {}
    for r in effect_rows:
        if (r.get("effect_name") or "").strip():
            by_eff.setdefault(r["effect_name"].strip(), set()).add(str(r["item_seq"]))
    for eff, s in sorted(by_eff.items()):
        if len(s) >= 2 and frozenset(s) not in taken:
            taken.add(frozenset(s))
            out.append({"kind": "EFFECT", "label": eff, "source": "MFDS_DUR", "seqs": sorted(s)})
    return out


async def load_dups(conn, seqs: list[str]) -> list[dict]:
    seqs = sorted({str(s) for s in seqs if s})
    if len(seqs) < 2:
        return []
    try:
        eff = await conn.execute_query_dict(SQL_EFFECT, [seqs])
    except Exception:  # noqa: BLE001
        log.warning("효능군중복 조회 실패", exc_info=True)
        eff = []
    have = {str(r["item_seq"]) for r in eff}
    if rest := [s for s in seqs if s not in have]:
        try:
            eff = list(eff) + [dict(r) for r in await conn.execute_query_dict(SQL_EFFECT_INGR, [rest])]
        except Exception:  # noqa: BLE001
            log.warning("성분별 효능군중복 조회 실패", exc_info=True)
    try:
        ing = await conn.execute_query_dict(SQL_INGR, [seqs])
    except Exception:  # noqa: BLE001
        log.warning("주성분 조회 실패", exc_info=True)
        ing = []
    try:
        per = await conn.execute_query_dict(SQL_PERMIT_INGR, [seqs])
    except Exception:  # noqa: BLE001
        log.warning("허가정보 주성분 조회 실패", exc_info=True)
        per = []
    return group_dups(eff, ing, per)
