"""안내서 API(12/4 시연판): 확인한 약의 공식 자료 원문을 모아 보여 준다. 안내서 본문은 AI 없이 규칙만, '쉬운 약 설명'(/guide/easy)만 AI가 쉬운 말로 옮긴다.

- G2 상당: GET /documents/{document_id}/guide  (저장 없이 그때그때 조립. guides 테이블·AI 풀어쓰기는 12/4 이후)
- 확인(약 연결)이 끝난 줄만 쓴다: matched_item_seq 있음, 'AI 안내 제외'가 아님.
"""
from __future__ import annotations

import json
import re
import time
import uuid

from fastapi import APIRouter
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from tortoise import connections

from app.apis.v1.review_routers import medicine_status
from app.dependencies.security import CurrentUserId
from app.services import age_check, alcohol_notes, easy_rules, easy_words, hira_cases
from app.services.approval import approval_cats
from app.services.dup_check import load_dups
from app.services.guide_builder import assemble_guide, is_adjunct, is_anticancer, permit_paragraphs
from app.services.inactive_status import official_status
from app.services.permit_pairs import load_pairs
from app.services.schedule_builder import build_schedule, build_table
from app.services.warning_split import alerts

guide_router = APIRouter(prefix="/documents", tags=["guides"])

SQL_ITEMS = """
SELECT item_id, line_no, drug_name, matched_item_seq::text AS item_seq, ai_excluded, confirmed_by, match_candidates
  FROM document_items WHERE document_id = $1 ORDER BY line_no
"""
SQL_MED = """
SELECT m.item_name, m.entp_name, m.class_no, m.class_name, m.spclty_pblc, d.ee_doc_data AS ee, m.efcy_qesitm AS e_efcy, d.ud_doc_data AS ud, d.storage_method AS storage, d.change_date
  FROM medicines m LEFT JOIN medicine_permit_detail d ON d.item_seq = m.item_seq::text
 WHERE m.item_seq = $1::item_seq_t
"""
SQL_WARN = """
SELECT warning_type, article_title, sentence, is_emergency, life_flags
  FROM drug_warnings WHERE item_seq = $1::item_seq_t ORDER BY article_seq, sentence_seq
"""
SQL_SCHEDULE_ITEMS = """
SELECT di.item_id, di.drug_name, di.matched_item_seq::text AS item_seq, m.item_name, di.dose_per_time, di.dose_unit, di.times_per_day,
       di.total_days, di.timing_text, di.include_in_analysis, di.dispensed_date
  FROM document_items di LEFT JOIN medicines m ON m.item_seq = di.matched_item_seq
 WHERE di.document_id = $1 ORDER BY di.line_no
"""
SQL_DUR_ITEMS = "SELECT dur_type, prohbt_content, remark, notification_date FROM fn_dur_items_for_medicine($1::text)"
# 품목번호로 이어진 DUR이 없을 때(새로 허가된 품목 등): 같은 성분 한 가지짜리 약의 임부금기·연령금기·노인주의를 참고로 보여 준다
SQL_DUR_BY_INGR = r"""SELECT DISTINCT a.dur_type, a.prohbt_content, a.remark, a.notification_date
  FROM medicine_permit_detail p
  JOIN dur_api_items a ON substring(a.main_ingr from '\[(M[0-9]+)\]') = substring(p.main_item_ingr from '\[(M[0-9]+)\]')
 WHERE p.item_seq::text = $1 AND p.main_item_ingr NOT LIKE '%|%' AND a.main_ingr NOT LIKE '%|%'
   AND a.dur_type IN ('임부금기','특정연령대금기','노인주의')
 ORDER BY a.dur_type, a.notification_date DESC LIMIT 20"""


SEQ_RE = re.compile(r"^\d{6,12}$")
PAREN = re.compile(r"\((?:[^()]|\([^()]*\))*\)")


class GuideBody(BaseModel):
    other_meds: str | None = None
    extra_item_seqs: list[str] = []   # 사용자가 직접 추가한 다른 약(저장하지 않고 이번 안내서에만 쓴다)
    diagnoses: list[dict] = []        # 추가로 올린 진단서의 병명(저장하지 않고 허가 효능 대조에만 쓴다)


async def _load_item(conn, item_seq: str, drug_name: str | None, item_id=None, added: bool = False):
    med = await conn.execute_query_dict(SQL_MED, [item_seq])
    if not med:
        return None
    m = med[0]
    warnings = await conn.execute_query_dict(SQL_WARN, [item_seq])
    dur_items = await conn.execute_query_dict(SQL_DUR_ITEMS, [item_seq])
    if not dur_items:
        try:
            dur_items = [dict(r, by_ingredient=True) for r in await conn.execute_query_dict(SQL_DUR_BY_INGR, [item_seq])]
        except Exception:  # noqa: BLE001
            dur_items = []
    try:  # 12/24: 술에 관한 원문은 주의사항 전체에서 찾는다(경고·금기·상호작용 포함)
        nb = await conn.execute_query_dict("SELECT nb_doc_data AS nb FROM medicine_permit_detail WHERE item_seq = $1", [item_seq])
    except Exception:  # noqa: BLE001
        nb = []
    flags = {}
    try:  # medicine_permit_flags 표가 아직 없거나 적재 전이면 구분 정보 없이 진행한다
        fl = await conn.execute_query_dict("SELECT rare_drug_yn, atc_code FROM medicine_permit_flags WHERE item_seq = $1", [item_seq])
        flags = fl[0] if fl else {}
    except Exception:  # noqa: BLE001
        flags = {}
    return {
        "item_id": item_id, "drug_name": drug_name or m["item_name"], "item_seq": item_seq,
        "item_name": m["item_name"], "entp_name": m["entp_name"], "ee": m["ee"], "e_efcy": m.get("e_efcy"), "ud": m["ud"],
        "storage": m["storage"], "change_date": m["change_date"],
        "warnings": alerts(nb[0]["nb"] if nb else None) + list(warnings), "dur_items": dur_items, "alcohol": alcohol_notes.summary(nb[0]["nb"] if nb else None, warnings),
        "status": await medicine_status(conn, item_seq), "added": added,
        "anticancer": is_anticancer(m.get("class_no"), m.get("class_name"), flags.get("atc_code")) or hira_cases.is_anticancer_seq(item_seq),
        "severe": hira_cases.is_severe_seq(item_seq), "nb_xml": nb[0]["nb"] if nb else None,
        "adjunct": is_adjunct(m.get("class_no"), m.get("spclty_pblc")),
        "rare": flags.get("rare_drug_yn") == "Y",
        "approval": await approval_cats(conn, m["item_name"]),
    }


async def _extra_seqs(conn, seqs: list[str], have: set[str]) -> list[str]:
    """직접 추가한 약의 번호만 걸러 쓴다(숫자 형식·중복 제거, 처방 약과 겹치면 뺀다)."""
    out = []
    for q in seqs[:20]:
        if SEQ_RE.match(q or "") and q not in have and q not in out:
            out.append(q)
    return out


def _dx_list(v) -> list[dict]:
    """documents.diagnoses(JSON 글자 또는 목록)를 병명 목록으로."""
    if isinstance(v, str):
        try:
            v = json.loads(v)
        except ValueError:
            return []
    return [d for d in (v or []) if isinstance(d, dict)][:30]


def _dx_label(dxs: list[dict]) -> list[str]:
    """서류 병명을 화면에 보일 글자로: 'C34.9 상세불명의 기관지 또는 폐의 악성 신생물'."""
    out = []
    for d in dxs:
        s = " ".join(x for x in (d.get("kcd_code"), d.get("name") or d.get("kcd_name")) if x)
        if s and s not in out:
            out.append(s)
    return out


def dx_cover(items: list[dict], dxs: list[dict]) -> dict[str, list[str]]:
    """약마다 서류 병명이 들어 있는 허가 효능·효과 문장(글자 찾기, 적합 판단 아님). 12/24: 승인 절차 약만이 아니라 모든 약을 견준다.
    효능 글이 없는 약은 견줄 수 없으므로 넣지 않는다."""
    from app.services.dx_match import core_terms, efficacy_sentences
    out: dict[str, list[str]] = {}
    for it in items:
        if not it.get("item_seq"):
            continue
        text = "\n".join(permit_paragraphs(it.get("ee"), True) or [(it.get("e_efcy") or "").strip()])
        if text.strip():
            out[it["item_seq"]] = list(dict.fromkeys(s for d in dxs for s in efficacy_sentences(text, core_terms(d))))[:3]
    return out


async def _build_guide(uid: int, document_id: uuid.UUID, other_meds: str | None, extra_seqs: list[str], extra_dx: list[dict] | None = None):
    conn = connections.get("default")
    doc = await conn.execute_query_dict(
        "SELECT status, diagnoses, visit_date FROM documents WHERE document_id = $1 AND user_id = $2 AND owner_check IN ('CONFIRMED_AUTO','CONFIRMED_SELF')", [document_id, uid])
    if not doc:
        return JSONResponse(status_code=404, content={"error_code": "NOT_FOUND", "message": "문서를 찾을 수 없어요."})
    rows = await conn.execute_query_dict(SQL_ITEMS, [document_id])
    items, skipped = [], []
    for r in rows:
        if r["ai_excluded"]:
            skipped.append({"drug_name": r["drug_name"], "reason": "AI 안내를 받지 않기로 하신 약이에요"})
            continue
        if not r["item_seq"]:
            st = await official_status(conn, r["drug_name"])  # 약을 고르지 않고 공식 허가 상태만 알린다
            why = (st["note"] + " 오래된 문서라면 지금은 약 정보를 확인할 수 없어요." if st
                   else "이 이름의 약을 찾지 못했어요.")
            skipped.append({"drug_name": r["drug_name"], "reason": "이름은 처방전 그대로 기록했어요(복약 시간표에도 들어 있어요). 연결된 약이 없어서 주의 정보는 안내할 수 없어요. " + why + " 약사에게 꼭 확인하세요."})
            continue
        it = await _load_item(conn, r["item_seq"], r["drug_name"], r["item_id"])
        if it is not None:
            cands = r.get("match_candidates") or []
            if isinstance(cands, str):
                try:
                    cands = json.loads(cands)
                except ValueError:
                    cands = []
            it["ingredient_match"] = any(c.get("item_seq") == r["item_seq"] and c.get("ingredient_name_match") for c in cands)
        if it is None:
            skipped.append({"drug_name": r["drug_name"], "reason": "공식 자료에서 이 약을 찾지 못했어요"})
            continue
        items.append(it)
    main_seqs = {i["item_seq"] for i in items}
    same_rx = sorted({q for q in extra_seqs[:20] if SEQ_RE.match(q or "") and (q in main_seqs or extra_seqs.count(q) > 1)})  # 같은 약이 또 올라옴 = 중복 처방
    for q in await _extra_seqs(conn, extra_seqs, main_seqs):
        it = await _load_item(conn, q, None, None, added=True)
        if it is not None:
            items.append(it)
    pairs = []
    seqs = [i["item_seq"] for i in items]
    if len(seqs) >= 2:
        pairs = await load_pairs(conn, seqs, with_cond=True)
    dxs = _dx_list(doc[0].get("diagnoses")) + [d for d in (extra_dx or [])[:20] if isinstance(d, dict)]
    from app.services.dx_match import core_terms
    rx_date = str(doc[0].get("visit_date") or "")[:10] or None
    regimen = hira_cases.regimen_cases(items, [d.get("kcd_code") or "" for d in dxs], rx_date)
    terms = [t for d in dxs for t in core_terms(d)]
    general = {i["item_seq"]: hira_cases.general_cases(i["item_seq"], terms) for i in items if not i.get("anticancer")}
    dups = (await load_dups(conn, seqs)) + [{"kind": "SAMEDRUG", "seqs": [q], "label": None} for q in same_rx]
    cover = dx_cover(items, dxs)
    out = {"document_id": str(document_id), **assemble_guide(items, pairs, skipped, other_meds if other_meds in ("yes", "no", "later") else None, dups, approval_dx=(bool(dxs), cover, _dx_label(dxs), regimen, general))}
    # 회원 성별이 남성(M)으로 등록돼 있으면 임부 금기 항목은 지우지 않고 회색(muted)으로 표시한다. 성별이 비어 있거나 여성이면 그대로 둔다.
    try:
        u = await conn.execute_query_dict("SELECT gender, birth_year FROM users WHERE user_id = $1", [uid])
        sex = (u[0]["gender"] if u else None)
        by = (u[0].get("birth_year") if u else None)
    except Exception:  # noqa: BLE001
        sex, by = None, None
    out["member_sex"] = sex
    from app.services.sex_alert import sex_alerts
    out["sex_alerts"] = sex_alerts(out.get("items", []), sex)
    for a in out["sex_alerts"]:
        out.setdefault("ask_professional", []).insert(0, {"question": f"{a['item_name']}: 여성에게 사용하지 않는 약으로 알려져 있어요. 처방이 맞는지 확인해 주세요.",
                                                          "reason": "식약처 금기 정보에 여성에게 사용할 수 없다고 등록되어 있어요.", "level": "BAN"})
    from datetime import date

    from app.services.dur_relevance import adjust
    adjust(out.get("items", []), dups, sex, (date.today().year - int(by)) if by else None)  # 12/17: 겹침·나이·성별에 맞지 않는 DUR 표시 정리
    _add_age_note(out, items, cover, int(by) if by else None)
    from app.services.guide_builder import drop_keep_taking
    drop_keep_taking(out)
    return out


def _add_age_note(out: dict, items: list[dict], cover: dict, birth_year: int | None) -> None:
    """19세 미만이면 약마다 허가된 나이를 견주어 확인을 안내한다(12/25)."""
    from datetime import date

    from app.services.approval_status import STOP
    if not birth_year or (age := date.today().year - birth_year) >= age_check.ADULT_AGE:
        return
    hits = []
    for it in items:
        text = "\n".join(permit_paragraphs(it.get("ee"), True) or [(it.get("e_efcy") or "").strip()])
        h = age_check.check(it["item_name"], text, it.get("nb_xml"), age, cover.get(it.get("item_seq")))
        if h:
            hits.append(h)
    if not hits:
        return
    out["approval_notes"].insert(0, age_check.note(hits, birth_year, STOP))
    names = ", ".join(PAREN.sub("", h["drug"]).strip() for h in hits)
    out["ask_professional"].insert(0, {"question": f"{names}: 이 나이의 어린이·청소년에게 써도 되는 약인가요? 용량도 나이와 몸무게에 맞는지 알려 주세요.",
                                       "reason": "허가 문서에 적힌 나이를 확인해야 해요.", "level": "APR"})
    if not out.get("approval_banner"):
        out["approval_banner"] = "◆ 어린이·청소년에게 써도 되는지 확인이 필요한 약이 있어요. 나이에 맞는 약과 용량인지 병원에 확인하세요. " + STOP
    out["approval_alert_names"] = list(dict.fromkeys([*(out.get("approval_alert_names") or []), *[h["drug"] for h in hits]]))


@guide_router.get("/{document_id}/guide")
async def get_guide(uid: CurrentUserId, document_id: uuid.UUID, other_meds: str | None = None):
    return await _build_guide(uid, document_id, other_meds, [])


@guide_router.post("/{document_id}/guide")
async def post_guide(uid: CurrentUserId, document_id: uuid.UUID, body: GuideBody):
    """다른 약을 직접 추가한 경우: 추가한 약(번호만)을 저장하지 않고 이번 안내서에만 넣어 조립한다."""
    return await _build_guide(uid, document_id, body.other_meds, body.extra_item_seqs, body.diagnoses)


EASY_TYPES = ("ADVERSE", "CAUTION", "CONTRAINDICATION", "DAILY_LIFE")
EASY_MARKUP = re.compile(r"</?[a-zA-Z][^>]*>|style\s*=")
_EASY_CACHE: dict[tuple, dict] = {}  # 같은 처방은 한 번만 만들어 같은 문장을 보여 준다(서버가 꺼지면 사라짐)


def _clip(text: str, limit: int) -> str:
    return text if len(text) <= limit else text[:limit].rsplit(" ", 1)[0]


@guide_router.get("/{document_id}/guide/easy")
async def get_guide_easy(uid: CurrentUserId, document_id: uuid.UUID, ai: bool = True):
    return await _build_easy(uid, document_id, [], ai)


AI_DECLINED_NOTE = "아직 쉬운 약 설명이 없어요. 약마다 있는 허가 정보 원문을 확인해 주세요."


class EasyBody(BaseModel):
    extra_item_seqs: list[str] = []


@guide_router.post("/{document_id}/guide/easy")
async def post_guide_easy(uid: CurrentUserId, document_id: uuid.UUID, body: EasyBody, ai: bool = True):
    return await _build_easy(uid, document_id, body.extra_item_seqs, ai)


async def _build_easy(uid: int, document_id: uuid.UUID, extra_seqs: list[str], ai: bool = True):
    """안내서 '쉬운 약 설명'(AI 작성): 허가 원문을 약마다 쓰임·먹는 법·주의 3줄로 쉽게 옮긴다. 실패하면 available=false.
    ai=False: 이용자가 AI 사용에 동의하지 않았으면 AI를 부르지 않는다. 기록된 동의(consent_logs)가 없어도 부르지 않는다."""
    from app.repositories.document_repository import has_ai_consent
    if ai and not await has_ai_consent(document_id, uid):
        ai = False
    t0 = time.perf_counter()
    conn = connections.get("default")
    doc = await conn.execute_query_dict(
        "SELECT status FROM documents WHERE document_id = $1 AND user_id = $2 AND owner_check IN ('CONFIRMED_AUTO','CONFIRMED_SELF')", [document_id, uid])
    if not doc:
        return JSONResponse(status_code=404, content={"error_code": "NOT_FOUND", "message": "문서를 찾을 수 없어요."})
    rows = await conn.execute_query_dict(
        "SELECT matched_item_seq::text AS item_seq, drug_name, timing_text, dose_per_time, dose_unit, times_per_day, total_days FROM document_items "
        "WHERE document_id = $1 AND matched_item_seq IS NOT NULL AND coalesce(ai_excluded, false) = false ORDER BY line_no",
        [document_id])
    rows = list(rows)
    have = {r["item_seq"] for r in rows}
    rows += [{"item_seq": q, "drug_name": None, "timing_text": None} for q in await _extra_seqs(conn, extra_seqs, have)]
    if not ai:  # AI 미동의: 식약처 허가 문서를 정해 둔 쉬운 문장으로 보여 준다(12/25)
        return _with_rx(await _easy_without_ai(conn, rows), rows)
    try:
        u = await conn.execute_query_dict("SELECT gender FROM users WHERE user_id = $1", [uid])
        male = bool(u) and str(u[0]["gender"] or "").upper() in ("M", "MALE")
    except Exception:  # noqa: BLE001
        male = False
    preg = re.compile(r"임부|임신|수유|태아|태자|가임")
    drugs, seen = [], set()
    for r in rows:
        if r["item_seq"] in seen:
            continue
        seen.add(r["item_seq"])
        med = await conn.execute_query_dict(
            "SELECT m.item_name, m.efcy_qesitm AS e_efcy, m.use_method_qesitm AS e_use, d.ee_doc_data AS ee, d.ud_doc_data AS ud "
            "FROM medicines m LEFT JOIN medicine_permit_detail d ON d.item_seq = m.item_seq::text WHERE m.item_seq = $1::item_seq_t",
            [r["item_seq"]])
        if not med:
            continue
        m = med[0]
        efficacy = " ".join(permit_paragraphs(m["ee"], True)[:3]) or (m["e_efcy"] or "").strip()
        usage = " ".join(permit_paragraphs(m["ud"])[:3]) or (m["e_use"] or "").strip()
        # 처방 시점은 '처방대로' 줄(_with_rx)로 따로 보여 준다. AI에는 약 설명서(허가 문서) 용법만 넘긴다(12/17: AI 글에 처방 시점이 섞여 '일반 용법' 표시와 어긋남)
        warn = await conn.execute_query_dict(SQL_WARN, [r["item_seq"]])
        sents = [w["sentence"] for w in warn
                 if w["warning_type"] in EASY_TYPES and w["sentence"] and not EASY_MARKUP.search(w["sentence"]) and 12 <= len(w["sentence"]) <= 160
                 and not (male and preg.search(w["sentence"]))]  # 남성 회원에게는 임부·수유 문구를 쉬운 설명 근거로 쓰지 않는다
        drugs.append({"n": len(drugs) + 1, "item_seq": r["item_seq"], "name": m["item_name"],
                      "efficacy": _clip(efficacy, 400), "usage": _clip(usage, 500), "caution": _clip(" ".join(sents[:6]), 700)})
    key = (str(document_id), male, tuple(d["item_seq"] for d in drugs))
    res = _EASY_CACHE.get(key)
    if res is None:
        res = await easy_words.simplify_guide(drugs)
        if res:
            _EASY_CACHE[key] = res
    easy_words.log.warning("시간: 쉬운 약 설명 %.1f초 (%s/%s개) 남성=%s", time.perf_counter() - t0, len(res or {}), len(drugs), male)
    res = res or {}
    items = [{"item_seq": d["item_seq"], "item_name": d["name"], **res[d["n"]], "source": "AI",
              "detail": _easy_detail(d["efficacy"], d["usage"], [d["caution"]])} for d in drugs if d["n"] in res]
    # AI 글이 검사를 통과하지 못한 약은 AI 없는 경로(정해 둔 쉬운 문장)로 채운다(12/17: AI가 실패하면 아무것도 안 나오던 문제)
    failed = {d["item_seq"] for d in drugs if d["n"] not in res}
    fb = await _easy_without_ai(conn, [r for r in rows if r["item_seq"] in failed]) if failed else {"items": []}
    order = {d["item_seq"]: d["n"] for d in drugs}
    items = sorted(items + fb.get("items", []), key=lambda x: order.get(x["item_seq"], 99))
    if not items:
        return {"available": False, "items": [], "note": "쉬운 설명을 만들지 못했어요. 아래 허가 정보 원문을 확인해 주세요."}
    note = "공식 자료(식약처 허가 문서)를 근거로 AI가 쉬운 말로 옮겼어요. 원문은 약마다 있는 허가 정보에서 확인하세요."
    if fb.get("items"):
        note += " AI 설명이 검사를 통과하지 못한 약은 식약처 자료를 정해 둔 쉬운 문장으로 보여 드려요."
    if len(items) < len(drugs):
        note += f" 쉬운 설명이 없는 약 {len(drugs) - len(items)}개는 약마다 있는 허가 정보 원문을 확인해 주세요."
    return _with_rx({"available": True, "ai_generated": bool(res), "items": items, "note": note + " 정확한 복용은 처방과 약사 안내를 따르세요."}, rows)


def _num_txt(v) -> str:
    f = float(v)
    return "반" if f == 0.5 else (str(int(f)) if f.is_integer() else str(f))


def rx_text(r: dict) -> str | None:
    """서류에서 읽고 이용자가 확인한 처방 용법 한 줄. 세 칸이 다 없으면 None(지어내지 않는다)."""
    parts = []
    if r.get("dose_per_time"):
        parts.append(f"1회 {_num_txt(r['dose_per_time'])}{r.get('dose_unit') or ''}")
    if r.get("times_per_day"):
        parts.append(f"하루 {int(r['times_per_day'])}번")
    if r.get("total_days"):
        parts.append(f"{int(r['total_days'])}일")
    timing = (r.get("timing_text") or "").strip()
    if timing:
        parts.append(timing)
    return ", ".join(parts) if parts else None


def _with_rx(out: dict, rows: list[dict]) -> dict:
    """쉬운 설명의 '먹는 법'은 약 상자의 일반 설명이라, 처방받은 용법을 그 위에 먼저 붙인다(12/17)."""
    rx = {r["item_seq"]: t for r in rows if (t := rx_text(r))}
    for it in out.get("items") or []:
        if it.get("item_seq") in rx:
            it["rx"] = rx[it["item_seq"]]
    return out


_TAG = re.compile(r"<[^>]+>")
SQL_EASY_NOAI = """
SELECT m.item_seq::text AS item_seq, m.item_name, m.efcy_qesitm AS e, m.use_method_qesitm AS u,
       concat_ws(' ', m.atpn_warn_qesitm, m.atpn_qesitm) AS c, d.ee_doc_data AS ee, d.ud_doc_data AS ud, d.nb_doc_data AS nb
  FROM medicines m LEFT JOIN medicine_permit_detail d ON d.item_seq = m.item_seq::text WHERE m.item_seq = $1::item_seq_t
"""
SQL_EASY_PRE = """
SELECT efficacy AS e, usage AS u, caution AS c, generator FROM medicine_easy_texts
 WHERE item_seq = $1::item_seq_t AND validated
"""


# 12/25: AI를 쓰지 않아도 모든 약에 같은 모양의 짧은 설명(쓰임·주의 한두 줄)을 보여 준다. 원문은 '자세히 보기'에 둔다.
NOAI_LEAD_SOME = "식약처 자료에서 중요한 내용만 골라 짧게 정리했어요."
NOAI_LEAD_NONE = "올리신 약은 아직 쉬운 약 설명이 없어요."


def _easy_detail(efficacy: str, usage: str, cautions: list[str]) -> dict:
    """'자세히 보기'에 넣을 원문(고치지 않고 길면 뒤를 줄인다)."""
    return {"efficacy": easy_rules.short(efficacy), "usage": easy_rules.short(usage),
            "cautions": [easy_rules.short(c, 400) for c in cautions if c and c.strip()]}


def _caution_sentences(nb: str | None, easy: str | None) -> list[str]:
    """주의 근거 문장: 경고 → 투여하지 말 것 → 신중히 → 일반적 주의 순서. 허가 문서가 없으면 e약은요 주의."""
    from app.services.warning_split import alerts, split_nb
    try:
        ws = split_nb(nb)[0] if nb else []
    except ValueError:
        ws = []
    out = [a["sentence"] for a in alerts(nb)]
    for t in ("CONTRAINDICATION", "CAUTION", "DAILY_LIFE"):
        out += [w.sentence for w in ws if w.warning_type == t]
    e = re.sub(r"\s+", " ", _TAG.sub(" ", easy or "")).strip()
    return out + ([x.strip() for x in re.split(r"(?<=[.!?])(?!\d)\s*", e) if x.strip()] if e else [])


async def _easy_without_ai(conn, rows: list[dict]) -> dict:
    """AI를 부르지 않는 쉬운 설명. 순서: ① medicine_easy_texts(검증 통과분) ② 허가 문서에서 찾은 내용을 정해 둔 쉬운 문장으로(easy_rules).
    허가 문서도 e약은요도 없는 약만 빠진다."""
    items, missing, seen, pre_used = [], 0, set(), False
    for r in rows:
        q = r["item_seq"]
        if q in seen:
            continue
        seen.add(q)
        try:
            pre = await conn.execute_query_dict(SQL_EASY_PRE, [q])
        except Exception:  # noqa: BLE001  패치 전(표 없음)에도 동작
            pre = []
        med = await conn.execute_query_dict(SQL_EASY_NOAI, [q])
        if not med:
            continue
        m = med[0]
        efficacy = " ".join(permit_paragraphs(m.get("ee"), True)) or _TAG.sub(" ", m["e"] or "").strip()
        usage = " ".join(permit_paragraphs(m.get("ud"))[:6]) or _TAG.sub(" ", m["u"] or "").strip()
        if pre:
            p, pre_used = pre[0], True
            items.append({"item_seq": q, "item_name": m["item_name"], "use": p["e"] or "", "how": p["u"] or "",
                          "caution": p["c"] or "", "source": p["generator"], "detail": _easy_detail(efficacy, usage, [])})
        elif efficacy or usage:
            b = easy_rules.build(efficacy, usage, _caution_sentences(m.get("nb"), m["c"]))
            src = b.pop("caution_src")
            items.append({"item_seq": q, "item_name": m["item_name"], **b, "source": "RULE", "detail": _easy_detail(efficacy, usage, src)})
        else:
            missing += 1
    note = ("AI 없이 식약처 허가 문서의 내용을 정해 둔 쉬운 문장으로 보여 드려요. 원문은 '자세히 보기'에 있어요."
            + (" 일부 약은 공개 자료로 미리 만들어 검증한 설명이에요." if pre_used else "")
            + (f" 자료가 없는 약 {missing}개는 약사에게 물어보세요." if missing else "")
            + " 정확한 복용은 처방과 약사 안내를 따르세요.")
    base = {"ai_declined": True, "ai_generated": False, "ai_option": ""}
    if not items:
        if not missing:
            return {**base, "available": False, "items": [], "lead": "", "note": AI_DECLINED_NOTE}
        return {**base, "available": False, "items": [], "lead": NOAI_LEAD_NONE,
                "note": "약마다 있는 허가 정보 원문을 확인하고, 궁금한 점은 약사에게 물어보세요."}
    return {**base, "available": True, "items": items, "lead": NOAI_LEAD_SOME, "note": note}


@guide_router.get("/{document_id}/schedule")
async def get_schedule(uid: CurrentUserId, document_id: uuid.UUID):
    """복약 시간표(규칙만, 저장 없음). AI 안내를 받지 않기로 한 약도 시간표에는 들어간다(D-14)."""
    return await _build_schedule(uid, document_id, [], [])


class ScheduleBody(BaseModel):
    extra: list[dict] = []  # [{document_id, item_seqs:[...]}] 서류 한 장 더 올려 합친 약
    added_seqs: list[str] = []  # 사용자가 직접 추가한 약(복용 시간은 처방이 없어 칸에 넣지 않는다)


@guide_router.post("/{document_id}/schedule")
async def post_schedule(uid: CurrentUserId, document_id: uuid.UUID, body: ScheduleBody):
    """합친 서류의 약 중 처방전·약봉투의 약은 그 서류의 복용 시간으로 시간표에 넣는다(진료기록의 과거 약은 넣지 않는다)."""
    return await _build_schedule(uid, document_id, body.extra[:8], body.added_seqs[:20])


async def _build_schedule(uid: int, document_id: uuid.UUID, extra: list[dict], added_seqs: list[str]):
    conn = connections.get("default")
    doc = await conn.execute_query_dict(
        "SELECT status FROM documents WHERE document_id = $1 AND user_id = $2 AND owner_check IN ('CONFIRMED_AUTO','CONFIRMED_SELF')", [document_id, uid])
    if not doc:
        return JSONResponse(status_code=404, content={"error_code": "NOT_FOUND", "message": "문서를 찾을 수 없어요."})
    rows = list(await conn.execute_query_dict(SQL_SCHEDULE_ITEMS, [document_id]))
    merge_notes = []
    same_seqs: set[str] = set()
    have = {r["item_seq"] for r in rows if r["item_seq"]}
    for e in extra:
        try:
            did = uuid.UUID(str(e.get("document_id")))
        except ValueError:
            continue
        pick = {q for q in (e.get("item_seqs") or [])[:20] if SEQ_RE.match(str(q))}
        meta = await conn.execute_query_dict(
            "SELECT doc_type FROM documents WHERE document_id = $1 AND user_id = $2", [did, uid])
        if not meta or not pick:
            continue
        if meta[0]["doc_type"] == "MEDICAL_RECORD_PDF":
            merge_notes.append("진료기록에서 합친 약은 과거 처방일 수 있어서 복약 시간표에는 넣지 않았어요.")
            continue
        same_seqs |= pick & have  # 이미 있는 약이 또 올라옴 = 중복 처방
        got = set()
        for r in await conn.execute_query_dict(SQL_SCHEDULE_ITEMS, [did]):
            if r["item_seq"] in pick and r["item_seq"] not in have:
                have.add(r["item_seq"])
                got.add(r["item_seq"])
                rows.append(r)
        # 후보에서 골라 합친 약은 그 서류의 줄에 연결돼 있지 않아 칸에 넣을 수 없다 → 빠뜨리지 않고 아래 칸에 따로 보여 준다
        added_seqs = list(added_seqs) + [q for q in sorted(pick) if q not in got and q not in have and q not in added_seqs]
        merge_notes.append("합친 서류의 약은 처음 서류의 처방일부터 계산했어요. 처방일이 다르면 약사에게 확인하세요.")
    vd = await conn.execute_query_dict("SELECT visit_date FROM documents WHERE document_id = $1", [document_id])
    seqs = sorted({r["item_seq"] for r in rows if r["item_seq"] and r.get("include_in_analysis") is not False})
    pair_rows, usage = [], {}
    if len(seqs) >= 2:
        pair_rows = await load_pairs(conn, seqs)
    for r in rows:
        if r["item_seq"] and r.get("include_in_analysis") is not False:
            d = await conn.execute_query_dict("SELECT ud_doc_data AS ud FROM medicine_permit_detail WHERE item_seq = $1", [r["item_seq"]])
            usage[r["item_id"]] = permit_paragraphs(d[0]["ud"]) if d else []
    table = build_table(rows, vd[0]["visit_date"] if vd else None, pair_rows, usage)
    added = []  # 직접 추가한 약: 처방 복용법이 없으므로 칸에 넣지 않고, 허가 문서 용법 원문과 함께 따로 보여 준다
    for q in added_seqs:
        if not SEQ_RE.match(str(q)):
            continue
        if q in have:
            same_seqs.add(q)
            continue
        m = await conn.execute_query_dict("SELECT item_name FROM medicines WHERE item_seq = $1::item_seq_t", [q])
        if not m:
            continue
        have.add(q)
        d = await conn.execute_query_dict("SELECT ud_doc_data AS ud FROM medicine_permit_detail WHERE item_seq = $1", [q])
        added.append({"item_seq": q, "item_name": m[0]["item_name"], "usage": (permit_paragraphs(d[0]["ud"]) if d else [])[:3]})
    all_seqs = sorted({r["item_seq"] for r in rows if r["item_seq"] and r.get("include_in_analysis") is not False} | {a["item_seq"] for a in added})
    names = {r["item_seq"]: r.get("item_name") or r["drug_name"] for r in rows if r["item_seq"]}
    names.update({a["item_seq"]: a["item_name"] for a in added})
    risk_ban, risk_dup = set(), set()  # 시간표 칸의 약 이름에 표시하려고 이름만 모은다
    dup_notes = []
    for g in await load_dups(conn, all_seqs):
        grp = " + ".join(PAREN.sub("", names.get(q, q)).strip() for q in g["seqs"])
        risk_dup.update(PAREN.sub("", names.get(q, q)).strip() for q in g["seqs"])
        dup_notes.append(f"{grp}: " + ((f"같은 성분({g['label']})이 들어 있는 약으로 등록되어 있어요(식약처 허가정보)." if g.get("label") else "같은 주성분이 들어 있는 약으로 등록되어 있어요(건강보험심사평가원 약가 정보).") if g["kind"] == "INGREDIENT"
                         else f"같은 효능군({g['label']})으로 등록되어 있어요(식약처 DUR 효능군 중복 정보)."))
    ban_notes, seen_ban = [], set()  # 함께 복용 금기: 같은 칸이 아니어도, 직접 추가한 약이어도 모두 보여 준다(안내서·상담과 같게)
    if len(all_seqs) >= 2:
        for pr in await load_pairs(conn, all_seqs):
            key = frozenset((pr["item_seq_a"], pr["item_seq_b"]))
            if key in seen_ban:
                continue
            seen_ban.add(key)
            risk_ban.update(PAREN.sub("", names.get(q, q)).strip() for q in (pr["item_seq_a"], pr["item_seq_b"]))
            ban_notes.append({"drugs": [PAREN.sub("", names.get(q, q)).strip() for q in (pr["item_seq_a"], pr["item_seq_b"])],
                              "text": (pr.get("prohbt_content") or "").strip() or "식약처 금기·주의 정보에 함께 먹으면 안 되는 약으로 등록되어 있어요."})
    for q in sorted(same_seqs):  # 같은 약이 서로 다른 서류(또는 직접 추가)에 또 올라 있음
        nm = PAREN.sub("", names.get(q, q)).strip()
        risk_dup.add(nm)
        dup_notes.append(f"{nm}: 같은 약이 다른 서류에도 있거나 직접 추가되어 있어요. 중복 처방일 수 있어요(올려 주신 서류).")
    return {"document_id": str(document_id), **build_schedule(rows), "table": table, "merge_notes": sorted(set(merge_notes)),
            "added_items": added, "dup_notes": dup_notes, "ban_notes": ban_notes,
            "risk_names": {"ban": sorted(risk_ban), "dup": sorted(risk_dup - risk_ban)}}


EASY_TYPES = ("ADVERSE", "CAUTION", "CONTRAINDICATION", "DAILY_LIFE")
EASY_MARKUP = re.compile(r"</?[a-zA-Z][^>]*>|style\s*=")
_EASY_CACHE: dict[tuple, dict] = {}  # 같은 처방은 한 번만 만들어 같은 문장을 보여 준다(서버가 꺼지면 사라짐)


class DxNotesBody(BaseModel):
    item_seqs: list[str]
    diagnoses: list[dict]


@guide_router.post("/guide/dx-notes")
async def dx_notes(uid: CurrentUserId, body: DxNotesBody):
    """서류에 적힌 병명과 관련된 주의·금기 문장을 약의 허가 문서 원문에서 찾아 그대로 돌려준다(판단·해석 없음)."""
    from app.services.dx_notes import clean_name, keywords_for, top_ban
    seqs = [q for q in body.item_seqs[:20] if SEQ_RE.match(q or "")]
    conn = connections.get("default")
    out, no_rule = [], []
    seen_dx = set()
    for dx in body.diagnoses[:30]:
        key = (dx.get("kcd_code") or clean_name(dx))
        if not key or key in seen_dx:
            continue
        seen_dx.add(key)
        from app.services.dx_match import core_terms
        kws = keywords_for(dx)
        terms_ = core_terms(dx)
        if not kws or not seqs:
            no_rule.append(clean_name(dx) or key)
            continue
        rx = "|".join(re.escape(k) for k in kws)
        rows = await conn.execute_query_dict(
            "SELECT w.item_seq::text AS item_seq, m.item_name, w.warning_type, w.sentence FROM drug_warnings w "
            "JOIN medicines m ON m.item_seq = w.item_seq "
            "WHERE w.item_seq::text = ANY($1::text[]) AND w.warning_type IN ('CAUTION','CONTRAINDICATION') AND w.sentence ~ $2 "
            "ORDER BY w.item_seq, w.article_seq, w.sentence_seq", [seqs, rx])
        per: dict[str, list] = {}
        for r in rows:
            sent = (r["sentence"] or "").strip()
            if EASY_MARKUP.search(sent) or not (6 <= len(sent) <= 200):
                continue
            lst = per.setdefault(r["item_seq"], [])
            top = top_ban(dx, r["warning_type"], sent)
            if (len(lst) < 2 or (top and not any(x["top"] for x in lst))) and sent not in [x["text"] for x in lst]:
                lst.append({"item_name": r["item_name"], "type": r["warning_type"], "text": sent, "top": top,
                            "direct": any(t in sent.replace(" ", "") for t in terms_)})
        out.append({"diagnosis": clean_name(dx), "kcd_code": dx.get("kcd_code"), "keywords": kws,
                    "notes": [n for v in per.values() for n in v]})
    return {"results": out, "no_rule": no_rule}


@guide_router.post("/guide/dx-match")
async def dx_match(uid: CurrentUserId, body: DxNotesBody):
    """서류의 병명이 각 약의 허가 효능·효과 원문에 있는지 찾아 그대로 보여 준다(적합 판단 없음, 근거 없으면 약사 확인)."""
    from app.services.dx_match import core_terms, efficacy_sentences
    seqs = [q for q in body.item_seqs[:20] if SEQ_RE.match(q or "")]
    conn = connections.get("default")
    from app.services.guide_builder import permit_paragraphs
    meds = await conn.execute_query_dict(
        "SELECT m.item_seq::text AS item_seq, m.item_name, d.ee_doc_data AS ee, m.efcy_qesitm AS e_efcy FROM medicines m "
        "LEFT JOIN medicine_permit_detail d ON d.item_seq = m.item_seq::text WHERE m.item_seq::text = ANY($1::text[])", [seqs]) if seqs else []
    out, seen = [], set()
    for dx in body.diagnoses[:30]:
        terms = core_terms(dx)
        key = dx.get("kcd_code") or "".join(terms)
        if not key or key in seen:
            continue
        seen.add(key)
        rows = []
        for m in meds:
            paras = permit_paragraphs(m["ee"], True) or [(m["e_efcy"] or "").strip()]
            sents = efficacy_sentences("\n".join(paras), terms)
            rows.append({"item_seq": m["item_seq"], "item_name": m["item_name"], "found": bool(sents), "sentences": sents})
        out.append({"diagnosis": (dx.get("name") or "").strip(), "kcd_code": dx.get("kcd_code"), "terms": terms, "drugs": rows})
    return {"results": out}
