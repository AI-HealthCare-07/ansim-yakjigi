"""documents·consent_logs 저장. 동의 유효성 검사는 DB 트리거(fn_documents_check_consent)가 맡는다."""
from __future__ import annotations

import uuid
from datetime import datetime

from tortoise.transactions import in_transaction

CONSENT_TERMS_VERSION = "doc-consent-v1-20261125"
AI_CONSENT_VERSION = "ai-cross-border-v1-20261226"

INSERT_CONSENT = """
INSERT INTO consent_logs (user_id, consent_type, action, terms_version, channel, scope, document_id, user_agent)
VALUES ($1, $2, 'AGREE', $3, 'UPLOAD', 'DOCUMENT', $4, $5)
RETURNING consent_log_id
"""

INSERT_DOCUMENT = """
INSERT INTO documents (document_id, user_id, consent_log_id, doc_type, source_track, original_filename,
                       mime_type, file_size_bytes, page_count, file_sha256, storage_path, purge_after)
VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11, $12)
RETURNING document_id, status, created_at, purge_after
"""


async def create_document_with_consents(
    *, document_id: uuid.UUID, user_id: int, doc_type: str, source_track: str, original_filename: str,
    mime_type: str, file_size_bytes: int, page_count: int | None, file_sha256: str, storage_path: str,
    purge_after: datetime, user_agent: str | None, consent_ai: bool = False,
) -> dict:
    """consent_logs.document_id 외래키는 DEFERRED라 문서 행보다 먼저 넣어도 커밋 때 검사된다."""
    async with in_transaction() as conn:
        rows = await conn.execute_query_dict(
            INSERT_CONSENT, [user_id, "DOCUMENT_PROCESSING", CONSENT_TERMS_VERSION, document_id, user_agent])
        doc_consent_id = rows[0]["consent_log_id"]
        await conn.execute_query_dict(
            INSERT_CONSENT, [user_id, "HEALTH_SENSITIVE", CONSENT_TERMS_VERSION, document_id, user_agent])
        if consent_ai:  # [선택] AI 사용(국외 이전). 동의한 경우에만 기록한다(patches/20261216_ai_optional.sql 필요)
            await conn.execute_query_dict(
                INSERT_CONSENT, [user_id, "AI_CROSS_BORDER", AI_CONSENT_VERSION, document_id, user_agent])
        rows = await conn.execute_query_dict(INSERT_DOCUMENT, [
            document_id, user_id, doc_consent_id, doc_type, source_track, original_filename,
            mime_type, file_size_bytes, page_count, file_sha256, storage_path, purge_after])
        return rows[0]


UPDATE_OCR_QUALITY = """
UPDATE documents
   SET status = $2, extraction_method = 'IMAGE_OCR', ocr_avg_confidence = $3,
       ocr_char_count = $4, error_code = $5, ocr_raw = $6::jsonb, extracted_at = now()
 WHERE document_id = $1
RETURNING status
"""


async def update_ocr_quality(document_id, status: str, avg_confidence, char_count: int | None,
                             error_code: str | None, ocr_raw: str | None = None) -> None:
    from tortoise import connections
    await connections.get("default").execute_query_dict(
        UPDATE_OCR_QUALITY, [document_id, status, avg_confidence, char_count, error_code, ocr_raw])


async def save_patient_fp(document_id, fp: dict | None) -> None:
    import json
    from tortoise import connections
    await connections.get("default").execute_query_dict(
        "UPDATE documents SET patient_fp = $2::jsonb WHERE document_id = $1",
        [document_id, json.dumps(fp) if fp and (fp.get("b") or fp.get("n")) else None])


async def get_patient_fp(document_id, user_id: int):
    import json
    from tortoise import connections
    rows = await connections.get("default").execute_query_dict(
        "SELECT patient_fp FROM documents WHERE document_id = $1 AND user_id = $2", [document_id, user_id])
    if not rows:
        return None, False
    v = rows[0]["patient_fp"]
    return (json.loads(v) if isinstance(v, str) else v), True


async def get_for_structure(document_id, user_id: int):
    from tortoise import connections
    rows = await connections.get("default").execute_query_dict(
        "SELECT status, ocr_raw, source_track, storage_path, owner_check FROM documents WHERE document_id = $1 AND user_id = $2",
        [document_id, user_id])
    return rows[0] if rows else None


async def save_structured(document_id, structured_json: str, visit_date, diagnoses_json: str) -> None:
    from tortoise import connections
    await connections.get("default").execute_query_dict(
        "UPDATE documents SET status = 'STRUCTURED', structured_json = $2::jsonb,"
        " visit_date = $3, diagnoses = $4::jsonb WHERE document_id = $1",
        [document_id, structured_json, visit_date, diagnoses_json])


async def list_confirmed(user_id: int) -> list[dict]:
    """약 확인을 마친 서류와 그 약 이름. 모르겠다고 남긴 약은 서류에 적힌 이름을 쓴다."""
    from tortoise import connections
    rows = await connections.get("default").execute_query_dict(
        "SELECT d.document_id::text AS document_id, d.doc_type, d.visit_date, d.created_at,"
        " coalesce(array_agg(coalesce(m.item_name, i.drug_name) ORDER BY i.line_no) FILTER (WHERE i.item_id IS NOT NULL), '{}') AS drugs"
        "  FROM documents d LEFT JOIN document_items i ON i.document_id = d.document_id"
        "  LEFT JOIN medicines m ON m.item_seq = i.matched_item_seq"
        " WHERE d.user_id = $1 AND d.status = 'CONFIRMED' AND d.owner_check IN ('CONFIRMED_AUTO','CONFIRMED_SELF')"
        " GROUP BY d.document_id ORDER BY d.created_at DESC LIMIT 50", [user_id])
    return [dict(r, drugs=list(r["drugs"] or [])) for r in rows]


async def reset_items(document_id) -> None:
    """진료내역에서 약을 다시 고를 때 앞서 연결한 약을 지운다. 확인을 마친 서류는 건드리지 않는다."""
    from tortoise import connections
    await connections.get("default").execute_query_dict(
        "DELETE FROM document_items i USING documents d WHERE i.document_id = $1 AND d.document_id = i.document_id"
        " AND d.status IN ('STRUCTURED', 'MATCHED')", [document_id])


async def set_dispensed_dates(document_id, dates: list[str | None]) -> None:
    """진료내역에서 고른 약마다 조제일을 남긴다(dates는 약 순서). 시간표에서 남은 날수를 셀 때 쓴다."""
    from tortoise import connections
    conn = connections.get("default")
    for no, d in enumerate(dates, start=1):
        if d:
            await conn.execute_query_dict("UPDATE document_items SET dispensed_date = $3::text::date WHERE document_id = $1 AND line_no = $2",
                                          [document_id, no, d])


async def update_diagnoses(document_id, user_id: int, diagnoses_json: str):
    from tortoise import connections
    rows = await connections.get("default").execute_query_dict(
        "UPDATE documents SET diagnoses = $3::jsonb,"
        " structured_json = jsonb_set(coalesce(structured_json, '{}'::jsonb), '{diagnoses}', $3::jsonb)"
        " WHERE document_id = $1 AND user_id = $2 AND status IN ('STRUCTURED', 'MATCHED')"
        " RETURNING status",
        [document_id, user_id, diagnoses_json])
    return rows[0] if rows else None


async def mark_pdf_table_parse(document_id) -> None:
    from tortoise import connections
    await connections.get("default").execute_query_dict(
        "UPDATE documents SET extraction_method = 'PDF_TABLE_PARSE' WHERE document_id = $1", [document_id])


async def get_same_rx_meta(document_id, user_id: int):
    """같은 처방 판단에 쓰는 서류 종류·처방일. 내 서류가 아니면 (None, False)."""
    from tortoise import connections
    rows = await connections.get("default").execute_query_dict(
        "SELECT doc_type, visit_date FROM documents WHERE document_id = $1 AND user_id = $2", [document_id, user_id])
    return (rows[0], True) if rows else (None, False)


async def rx_seqs_among(seqs: list[str]) -> list[str]:
    """주어진 품목기준코드 중 전문의약품인 것."""
    from tortoise import connections
    from app.services.same_rx import is_rx_drug
    if not seqs:
        return []
    rows = await connections.get("default").execute_query_dict(
        "SELECT item_seq::text AS item_seq, spclty_pblc AS kind FROM medicines WHERE item_seq::text = ANY($1::text[])", [seqs])
    return [r["item_seq"] for r in rows if is_rx_drug(r["kind"])]


SQL_HAS_AI_CONSENT = """
SELECT 1 FROM consent_logs c
 WHERE c.user_id = $1 AND c.document_id = $2 AND c.consent_type = 'AI_CROSS_BORDER'
   AND c.action = 'AGREE'
   AND NOT EXISTS (SELECT 1 FROM consent_logs w
                    WHERE w.user_id = c.user_id AND w.document_id = c.document_id
                      AND w.consent_type = 'AI_CROSS_BORDER' AND w.action = 'WITHDRAW' AND w.created_at > c.created_at)
 LIMIT 1
"""


async def has_ai_consent(document_id, user_id: int) -> bool:
    """이 서류에 AI 사용(국외 이전) 선택 동의가 기록돼 있는지. 기록이 없거나 확인할 수 없으면 False(AI를 쓰지 않는 쪽)."""
    from tortoise import connections
    try:
        rows = await connections.get("default").execute_query_dict(SQL_HAS_AI_CONSENT, [user_id, document_id])
    except Exception:  # noqa: BLE001  (패치 전 DB 등)
        return False
    return bool(rows)
