from fastapi import APIRouter, File, Form, Query, Request, UploadFile
from fastapi.responses import JSONResponse

from app.dependencies.security import CurrentActorId, CurrentUserId
from app.services.documents import MAX_BYTES, UploadError, save_upload


document_router = APIRouter(prefix="/documents", tags=["documents"])


@document_router.get("")
async def my_documents(uid: CurrentActorId):
    """내 기록: 약 확인을 마친 본인 서류 목록(최근 50건). 지난 안내서를 다시 열거나 하나씩 지울 때 쓴다(12/28)."""
    from app.repositories.document_repository import list_confirmed
    return {"documents": await list_confirmed(uid)}


@document_router.post("", status_code=201)
async def upload_document(uid: CurrentUserId,
    request: Request,
    file: UploadFile = File(...),
    doc_type: str = Form(...),
    consent_document_processing: bool = Form(False),
    consent_health_sensitive: bool = Form(False),
    consent_ai: bool = Form(False),  # [선택] AI 사용(국외 이전) 동의
    pdf_password: str | None = Form(None, max_length=64),  # 비밀번호가 걸린 PDF를 여는 데만 쓰고 저장하지 않는다
):
    care_ctx = getattr(request.state, "care", None)
    if care_ctx and consent_ai:
        from app.services.care_scope import ai_allowed
        if not ai_allowed(care_ctx["scope"]):  # 12/21: AI(국외 이전)는 본인·법정대리인·후견인만 정한다
            return JSONResponse(status_code=403, content={"error_code": "CARE_NO_AI",
                                "message": "AI 사용은 본인(또는 법정대리인·후견인)만 정할 수 있어요. AI 없이 올려 주세요."})
    raw = await file.read(MAX_BYTES + 1)  # 20MB를 넘는지만 알면 되므로 그 이상은 읽지 않는다
    try:
        return await save_upload(
            user_id=uid, doc_type=doc_type, filename=file.filename, raw=raw,
            consent_document_processing=consent_document_processing,
            consent_health_sensitive=consent_health_sensitive, consent_ai=consent_ai, pdf_password=pdf_password,
            user_agent=request.headers.get("user-agent"),
        )
    except UploadError as e:
        return JSONResponse(status_code=e.status, content={"error_code": e.code, "message": e.message})


import json as _json
import uuid as _uuid

from app.repositories import document_repository as _repo
from app.services.ai_errors import classify_error
from app.services.structuring import StructuringError, structure_ocr
from app.services.matching import match_document

STRUCT_ERR_STATUS = {"PII_RESIDUAL": 422, "NO_API_KEY": 503, "STRUCTURE_INVALID": 502}


@document_router.post("/{document_id}/structure")
async def structure_document(uid: CurrentUserId, document_id: _uuid.UUID, ai: bool = Query(True)):
    """ai=False: 이용자가 AI 사용(국외 이전)에 동의하지 않았으면 서류 글자를 밖으로 보내지 않고 서버 안 규칙으로 정리한다."""
    row = await _repo.get_for_structure(document_id, uid)
    if row is None:
        return JSONResponse(status_code=404, content={"error_code": "NOT_FOUND", "message": "문서를 찾을 수 없어요."})
    if row.get("owner_check") not in ("CONFIRMED_AUTO", "CONFIRMED_SELF"):
        return JSONResponse(status_code=403, content={"error_code": "OWNER_NOT_CONFIRMED",
                            "message": "본인 서류인지 확인한 뒤에 정리할 수 있어요."})  # 확인 전에는 글자를 AI로 보내지 않는다
    if row.get("source_track") == "A_PDF_PARSE":
        return await _structure_pdf_table(document_id, row)
    raw = row["ocr_raw"]
    raw = _json.loads(raw) if isinstance(raw, str) else raw
    if not raw or row["status"] not in ("EXTRACTED", "STRUCTURED", "MATCHED"):
        return JSONResponse(status_code=409, content={
            "error_code": "NOT_READY", "message": "글자 읽기가 끝난 문서만 정리할 수 있어요."})
    from app.services.pdf_table import looks_like_history
    if looks_like_history(raw["lines"]):
        from pathlib import Path as _P

        from app.services.ocr import pdf_has_text_layer
        path = _P(row["storage_path"] or "")
        if path.suffix == ".pdf" and path.exists() and pdf_has_text_layer(path.read_bytes()):  # 글자가 든 PDF인데 표 모양을 모른다
            return JSONResponse(status_code=422, content={
                "error_code": "HISTORY_TABLE_UNKNOWN",
                "message": "이 진료내역 PDF의 표 모양은 아직 읽지 못해요. 처방전이나 약봉투를 사진으로 올려 주세요."})
        return JSONResponse(status_code=422, content={
            "error_code": "HISTORY_NOT_TEXT",
            "message": "진료내역 표가 그림으로 되어 있어 약을 정확히 읽을 수 없어요. 심평원에서 내려받은 PDF 파일을 그대로 올려 주세요. 화면을 찍거나 다시 인쇄해 저장한 파일은 읽지 못해요."})
    import logging as _lg
    import time as _t
    _t0 = _t.perf_counter()
    rule_dropped: list[str] = []
    ai = ai and await _repo.has_ai_consent(document_id, uid)  # 화면 값이 아니라 기록된 동의를 기준으로 한다
    if not ai:
        from app.services.rule_structuring import structure_rules
        doc = structure_rules(raw["lines"])
        from app.services.matching import gate_rule_drugs
        keep, rule_dropped = await gate_rule_drugs([d.model_dump(mode="json") for d in doc.drugs])
        if rule_dropped:  # 의약품 목록에 없는 줄은 약 이름이 아닌 것으로 보고 뺀다(화면에 이름을 알린다)
            doc.drugs = [d for i, d in enumerate(doc.drugs) if i in keep]
            doc.unclear.append("의약품 목록에서 찾지 못해 뺀 줄: " + ", ".join(rule_dropped))
        usage = {"model": "RULE", "attempts": 0, "input_tokens": 0, "output_tokens": 0}
        _lg.getLogger("uvicorn.error").warning("시간: 규칙 약 정리 %.2f초 (AI 미사용)", _t.perf_counter() - _t0)
    try:
        if ai:
            doc, usage = await structure_ocr(raw["lines"])
            _lg.getLogger("uvicorn.error").warning("시간: AI 약 정리 %.1f초", _t.perf_counter() - _t0)
    except StructuringError as e:
        return JSONResponse(status_code=STRUCT_ERR_STATUS.get(e.code, 500),
                            content={"error_code": e.code, "message": e.message})
    except Exception as e:
        import logging
        info = classify_error(e)
        logging.getLogger(__name__).exception("structure failed (%s): %s", info.code, document_id)  # 실제 원인은 로그에만 남긴다
        return JSONResponse(status_code=info.status, content={"error_code": info.code, "message": info.message})
    data = doc.model_dump(mode="json")
    await _enrich_diagnoses(data["diagnoses"])
    await _repo.save_structured(document_id, _json.dumps(data, ensure_ascii=False), doc.visit_date,
                                _json.dumps(data["diagnoses"], ensure_ascii=False))
    _t1 = _t.perf_counter()
    items = await match_document(document_id, data["drugs"])
    _lg.getLogger("uvicorn.error").warning("시간: 약 찾기 %.1f초", _t.perf_counter() - _t1)
    return {"document_id": str(document_id), "status": "MATCHED", "structured": data, "items": items, "usage": usage,
            "structured_by": "AI" if ai else "RULE", "rule_dropped": rule_dropped,
            "timing": {"ai_sec": round(_t1 - _t0, 2), "match_sec": round(_t.perf_counter() - _t1, 2)}}


_PDF_DRUG_KEYS = ("name", "edi_code", "dose_per_time", "dose_unit", "times_per_day", "total_days", "timing")


async def _parse_pdf(document_id, row):
    """진료내역 PDF의 표를 읽는다. 실패하면 화면에 보여 줄 응답(JSONResponse)을 돌려준다."""
    from pathlib import Path

    from starlette.concurrency import run_in_threadpool

    from app.services.pdf_table import UnsupportedPdf, parse_prescription_pdf
    if row["status"] not in ("UPLOADED", "STRUCTURED", "MATCHED") or not row["storage_path"]:
        return JSONResponse(status_code=409, content={
            "error_code": "NOT_READY", "message": "이 문서는 지금 정리할 수 없어요."})
    try:
        return await run_in_threadpool(lambda: parse_prescription_pdf(Path(row["storage_path"]).read_bytes()))
    except UnsupportedPdf:
        return JSONResponse(status_code=422, content={
            "error_code": "PDF_UNSUPPORTED",
            "message": "이 PDF는 아직 읽지 못해요. 처방 내용이 보이는 화면이나 종이를 사진으로 올려 주세요."})
    except Exception:
        import logging
        logging.getLogger(__name__).exception("pdf parse failed: %s", document_id)
        return JSONResponse(status_code=422, content={
            "error_code": "PDF_UNSUPPORTED", "message": "PDF를 읽는 중 문제가 생겼어요. 사진으로 올려 주세요."})


async def _structure_pdf_table(document_id, row):
    """글자가 든 PDF(심평원 처방조제정보 표)는 AI 없이 표를 직접 읽는다.

    여러 날짜의 약이 있으면 약을 연결하지 않고 고를 목록(pick)만 돌려준다. 이때 약과 병명은 저장하지 않는다(12/27)."""
    from datetime import datetime

    from app.core import config
    from app.services.history_pick import build_pick
    parsed = await _parse_pdf(document_id, row)
    if isinstance(parsed, JSONResponse):
        return parsed
    await _enrich_diagnoses(parsed["visits"])  # 사전의 공식 병명(띄어쓰기 있음)을 붙인다
    pick = build_pick(parsed, datetime.now(config.TIMEZONE).date())
    if pick:
        await _repo.reset_items(document_id)
        await _repo.save_structured(document_id, _json.dumps({"doc_kind": "MEDICAL_RECORD", "pick_required": True}), None, "[]")
        await _repo.mark_pdf_table_parse(document_id)
        return {"document_id": str(document_id), "status": "STRUCTURED", "structured": {"drugs": [], "diagnoses": [], "visits": []},
                "items": [], "usage": None, "pick": pick}
    return await _save_history(document_id, parsed)


async def _save_history(document_id, parsed: dict):
    from datetime import date as _date
    drugs = [{k: d.get(k) for k in _PDF_DRUG_KEYS} for d in parsed["drugs"]]
    visit = _date.fromisoformat(parsed["visit_date"]) if parsed["visit_date"] else None
    data = {"doc_kind": "MEDICAL_RECORD", "visit_date": parsed["visit_date"], "drugs": drugs,
            "diagnoses": parsed["diagnoses"], "visits": parsed.get("visits") or [], "unclear": []}
    await _enrich_diagnoses(data["diagnoses"])
    await _enrich_diagnoses(data["visits"])
    await _repo.save_structured(document_id, _json.dumps(data, ensure_ascii=False), visit,
                                _json.dumps(data["diagnoses"], ensure_ascii=False))
    await _repo.mark_pdf_table_parse(document_id)
    items = await match_document(document_id, drugs)
    await _repo.set_dispensed_dates(document_id, [d.get("date") for d in parsed["drugs"]])
    return {"document_id": str(document_id), "status": "MATCHED", "structured": data, "items": items, "usage": None}


from pydantic import BaseModel as _BaseModel, Field as _Field

from app.services.structuring import KCD_RE as _KCD_RE
from app.services.kcd import enrich_diagnoses as _enrich_diagnoses


class HistoryPick(_BaseModel):
    drug_ids: list[int] = _Field(max_length=100)
    dx_ids: list[int] = _Field(default_factory=list, max_length=500)


@document_router.post("/{document_id}/history-pick")
async def pick_history(uid: CurrentUserId, document_id: _uuid.UUID, body: HistoryPick):
    """진료내역 PDF에서 이용자가 고른 약과 병명만 저장하고 약을 연결한다. 번호는 /structure의 pick에 있는 id다."""
    from app.services.history_pick import apply_pick
    row = await _repo.get_for_structure(document_id, uid)
    if row is None:
        return JSONResponse(status_code=404, content={"error_code": "NOT_FOUND", "message": "문서를 찾을 수 없어요."})
    if row.get("owner_check") not in ("CONFIRMED_AUTO", "CONFIRMED_SELF"):
        return JSONResponse(status_code=403, content={"error_code": "OWNER_NOT_CONFIRMED",
                            "message": "본인 서류인지 확인한 뒤에 정리할 수 있어요."})
    if row.get("source_track") != "A_PDF_PARSE":
        return JSONResponse(status_code=409, content={"error_code": "NOT_HISTORY", "message": "진료내역 PDF에서만 고를 수 있어요."})
    if not body.drug_ids and not body.dx_ids:
        return JSONResponse(status_code=422, content={"error_code": "NOTHING_PICKED", "message": "약이나 병명을 하나 이상 선택해 주세요."})
    parsed = await _parse_pdf(document_id, row)
    if isinstance(parsed, JSONResponse):
        return parsed
    from datetime import datetime

    from app.core import config
    picked = apply_pick(parsed, body.drug_ids, body.dx_ids, datetime.now(config.TIMEZONE).date())
    if picked is None:
        return JSONResponse(status_code=422, content={"error_code": "BAD_PICK", "message": "선택한 내용을 다시 확인해 주세요."})
    await _repo.reset_items(document_id)
    return await _save_history(document_id, picked)


class DiagnosisEdit(_BaseModel):
    kcd_code: str | None = _Field(None, max_length=10)
    name: str | None = _Field(None, max_length=100)


class DiagnosesEditRequest(_BaseModel):
    diagnoses: list[DiagnosisEdit] = _Field(max_length=20)


@document_router.patch("/{document_id}/diagnoses")
async def edit_diagnoses(uid: CurrentUserId, document_id: _uuid.UUID, body: DiagnosesEditRequest):
    items = []
    for d in body.diagnoses:
        code = (d.kcd_code or "").strip().upper().replace(" ", "") or None
        if code and not _KCD_RE.match(code):
            return JSONResponse(status_code=400, content={
                "error_code": "INVALID_KCD", "message": f"상병코드 형식이 맞지 않아요: {code} (예: I10.9)"})
        name = (d.name or "").strip() or None
        if code or name:
            items.append({"kcd_code": code, "name": name, "kcd_autocorrected": False, "user_edited": True})
    await _enrich_diagnoses(items)
    row = await _repo.update_diagnoses(document_id, uid, _json.dumps(items, ensure_ascii=False))
    if row is None:
        return JSONResponse(status_code=409, content={
            "error_code": "NOT_EDITABLE", "message": "정리가 끝났고 아직 확정하지 않은 문서만 고칠 수 있어요."})
    return {"document_id": str(document_id), "status": row["status"], "diagnoses": items}


@document_router.get("/{document_id}/same-person/{other_id}")
async def same_person_check(uid: CurrentUserId, document_id: _uuid.UUID, other_id: _uuid.UUID):
    """두 서류가 같은 사람의 것인지(SAME/LIKELY/UNKNOWN/DIFFERENT). 이름·생년월일 원본이 아니라 해시 지문만 비교한다."""
    from app.services.pii_mask import same_person
    a, ok_a = await _repo.get_patient_fp(document_id, uid)
    b, ok_b = await _repo.get_patient_fp(other_id, uid)
    if not (ok_a and ok_b):
        return JSONResponse(status_code=404, content={"error_code": "NOT_FOUND", "message": "문서를 찾을 수 없어요."})
    return {"verdict": same_person(a, b)}


@document_router.get("/{document_id}/member-check")
async def member_check(uid: CurrentUserId, document_id: _uuid.UUID):
    """서류의 이름·생년월일이 로그인한 회원 본인과 맞는지(SAME/LIKELY/DIFFERENT/UNKNOWN). 해시 지문만 비교한다."""
    from tortoise import connections
    from app.core import config
    from app.services.pii_mask import differ_reason, member_fp, member_match, name_differs
    fp, ok = await _repo.get_patient_fp(document_id, uid)
    if not ok:
        return JSONResponse(status_code=404, content={"error_code": "NOT_FOUND", "message": "문서를 찾을 수 없어요."})
    rows = await connections.get("default").execute_query_dict("SELECT name, birth_year FROM users WHERE user_id = $1", [uid])
    if not rows:
        return {"verdict": "UNKNOWN"}
    me = member_fp(rows[0]["birth_year"], rows[0]["name"], config.SECRET_KEY)
    from app.services import owner_gate
    from app.services.doc_delete import delete_document
    conn = connections.get("default")
    doc = (await conn.execute_query_dict("SELECT owner_check, source_track FROM documents WHERE document_id = $1 AND user_id = $2", [document_id, uid]))[0]
    cur, verdict = doc["owner_check"], owner_gate.pdf_verdict(member_match(me, fp), doc["source_track"], fp)
    if cur == "PENDING" or verdict == "DIFFERENT":  # 다른 사람으로 보이면 언제든 막는다(PDF는 정리 뒤에야 이름이 읽힌다)
        nxt = owner_gate.after_upload(verdict)
        if nxt == "BLOCKED":  # 다른 사람 서류로 보이면 읽어 둔 내용과 원본을 바로 지운다
            await delete_document(uid, document_id)
            return {"verdict": verdict, "owner_check": "BLOCKED", "deleted": True, "reason": differ_reason(me, fp)}
        if nxt != cur:
            await conn.execute_query_dict(
                "UPDATE documents SET owner_check = $3, owner_confirmed_at = now() WHERE document_id = $1 AND user_id = $2", [document_id, uid, nxt])
        cur = nxt
    return {"verdict": verdict, "owner_check": cur, "name_differs": name_differs(me, fp),
            "reason": None if verdict == owner_gate.NO_ID else differ_reason(me, fp)}


class _OwnerAnswer(_BaseModel):
    is_mine: bool


@document_router.post("/{document_id}/owner-check")
async def owner_check(uid: CurrentUserId, document_id: _uuid.UUID, body: _OwnerAnswer):
    """'내 서류예요' 답변을 서버에 기록한다. 아니라고 하거나 다른 사람으로 보이면 서류를 지운다."""
    from tortoise import connections
    from app.core import config
    from app.services import owner_gate
    from app.services.doc_delete import delete_document
    from app.services.pii_mask import member_fp, member_match
    conn = connections.get("default")
    rows = await conn.execute_query_dict("SELECT owner_check, source_track FROM documents WHERE document_id = $1 AND user_id = $2", [document_id, uid])
    if not rows:
        return JSONResponse(status_code=404, content={"error_code": "NOT_FOUND", "message": "문서를 찾을 수 없어요."})
    fp, _ = await _repo.get_patient_fp(document_id, uid)
    me = await conn.execute_query_dict("SELECT name, birth_year FROM users WHERE user_id = $1", [uid])
    verdict = member_match(member_fp(me[0]["birth_year"], me[0]["name"], config.SECRET_KEY), fp) if me else "UNKNOWN"
    verdict = owner_gate.pdf_verdict(verdict, rows[0]["source_track"], fp) if me else verdict
    nxt = owner_gate.after_answer(rows[0]["owner_check"], verdict, body.is_mine)
    if nxt == "BLOCKED":
        await delete_document(uid, document_id)
        return {"owner_check": "BLOCKED", "deleted": True}
    await conn.execute_query_dict(
        "UPDATE documents SET owner_check = $3, owner_confirmed_at = now() WHERE document_id = $1 AND user_id = $2", [document_id, uid, nxt])
    return {"owner_check": nxt, "deleted": False}

@document_router.get("/member-info")
async def member_info(uid: CurrentUserId):
    """화면 위쪽에 보여 줄 로그인 회원 정보(이름·성별·출생 연도). 서류와 비교하는 기준이 이 회원이다."""
    from tortoise import connections
    rows = await connections.get("default").execute_query_dict(
        "SELECT name, birth_year, gender, email, phone FROM users WHERE user_id = $1", [uid])
    if not rows:
        return {"name": None, "gender": None, "gender_label": "확인 안 됨", "birth_year": None, "email_masked": None, "phone_masked": None}
    r = rows[0]
    g = str(r["gender"] or "").upper()
    label = "남성" if g in ("M", "MALE") else "여성" if g in ("F", "FEMALE") else "확인 안 됨"
    em = str(r["email"] or "")
    local, _, dom = em.partition("@")
    masked = (local[:2] + "***@" + dom) if dom else None  # 같은 이름의 다른 계정과 구분하도록 이메일 앞부분만 보여 준다
    ph = str(r.get("phone") or "")
    ph_masked = (ph[:3] + "-****-" + ph[-4:]) if len(ph) >= 10 else None  # 전화번호는 앞 3자리·끝 4자리만
    return {"name": r["name"], "gender": g or None, "gender_label": label, "birth_year": r["birth_year"],
            "email_masked": masked, "phone_masked": ph_masked}


@document_router.get("/{document_id}/same-rx/{other_id}")
async def same_rx_check(uid: CurrentUserId, document_id: _uuid.UUID, other_id: _uuid.UUID,
                        seqs: str = Query("", max_length=400)):
    """두 서류가 같은 처방의 서류인지(SAME/DIFFERENT/UNKNOWN)와, 넘긴 약 중 전문의약품(rx_seqs).
    같은 처방의 서류에서 전문의약품이 겹치는 것은 중복 처방이 아니다. 처방일만 비교하고 서류 내용은 돌려주지 않는다."""
    import re
    from app.services.same_rx import same_prescription
    a, ok_a = await _repo.get_same_rx_meta(document_id, uid)
    b, ok_b = await _repo.get_same_rx_meta(other_id, uid)
    if not (ok_a and ok_b):
        return JSONResponse(status_code=404, content={"error_code": "NOT_FOUND", "message": "문서를 찾을 수 없어요."})
    want = [q for q in seqs.split(",")[:20] if re.fullmatch(r"\d{6,12}", q)]
    return {"verdict": same_prescription(a, b), "rx_seqs": await _repo.rx_seqs_among(want)}


class _AiConsent(_BaseModel):
    agree: bool


@document_router.post("/{document_id}/ai-consent")
async def set_ai_consent(uid: CurrentUserId, document_id: _uuid.UUID, body: _AiConsent, request: Request):
    """안내서·복약상담 중에 [선택] AI 서비스 이용 동의를 하거나 철회한다(12/17). 동의 기록은 고치지 않고 새 행(AGREE/WITHDRAW)으로 쌓는다.
    이미 끝난 서류 읽기는 다시 하지 않고, 이후 쉬운 설명·상담부터 바뀐 선택을 따른다."""
    from tortoise import connections
    from app.repositories.document_repository import AI_CONSENT_VERSION
    conn = connections.get("default")
    rows = await conn.execute_query_dict("SELECT 1 FROM documents WHERE document_id = $1 AND user_id = $2", [document_id, uid])
    if not rows:
        return JSONResponse(status_code=404, content={"error_code": "NOT_FOUND", "message": "문서를 찾을 수 없어요."})
    now = await _repo.has_ai_consent(document_id, uid)
    if now != body.agree:
        await conn.execute_query_dict(
            "INSERT INTO consent_logs (user_id, consent_type, action, terms_version, channel, scope, document_id, user_agent)"
            " VALUES ($1, 'AI_CROSS_BORDER', $2, $3, 'WEB', 'DOCUMENT', $4, $5)",
            [uid, "AGREE" if body.agree else "WITHDRAW", AI_CONSENT_VERSION, document_id,
             (request.headers.get("user-agent") or "")[:300]])
    return {"ai": await _repo.has_ai_consent(document_id, uid)}
