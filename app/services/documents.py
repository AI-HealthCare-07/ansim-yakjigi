"""문서 업로드(DOC-001): 형식·크기·쪽수 검사, HEIC→JPG 변환, 비공개 폴더 저장, 동의와 함께 DB 기록."""
from __future__ import annotations

import hashlib
import io
import os
import re
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pillow_heif
import pymupdf
from PIL import Image

from app.repositories import document_repository as repo

pillow_heif.register_heif_opener()

MAX_BYTES = 20 * 1024 * 1024
MAX_PDF_PAGES = 50
UPLOAD_ROOT = Path("data/uploads")
RETENTION = timedelta(hours=24)
DOC_TYPES = {"PRESCRIPTION", "MED_BAG", "MEDICAL_RECORD_PDF", "OTHER"}
HEIC_BRANDS = {b"heic", b"heix", b"hevc", b"heim", b"heis", b"mif1", b"msf1"}


class UploadError(Exception):
    def __init__(self, status: int, code: str, message: str):
        super().__init__(message)
        self.status, self.code, self.message = status, code, message


def sniff_mime(data: bytes) -> str | None:
    if data[:3] == b"\xff\xd8\xff":
        return "image/jpeg"
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return "image/png"
    if data[:5] == b"%PDF-":
        return "application/pdf"
    if data[4:8] == b"ftyp" and data[8:12] in HEIC_BRANDS:
        return "image/heic"
    return None


@dataclass
class PreparedFile:
    data: bytes
    mime_type: str
    ext: str
    page_count: int | None
    sha256: str


def password_birth(password: str | None) -> str | None:
    """비밀번호가 생년월일(8자리 또는 6자리)이면 YYMMDD. 심평원 진료내역 PDF는 비밀번호가 본인 생년월일이라 본인 확인에 쓴다(12/25)."""
    p = re.sub(r"[\s.\-/]", "", password or "")
    if not re.fullmatch(r"(?:(?:19|20)\d{6}|\d{6})", p):
        return None
    ymd = p[-6:]
    return ymd if 1 <= int(ymd[2:4]) <= 12 and 1 <= int(ymd[4:]) <= 31 else None


def prepare_file(raw: bytes, password: str | None = None) -> PreparedFile:
    if not raw:
        raise UploadError(400, "EMPTY_FILE", "빈 파일이에요.")
    if len(raw) > MAX_BYTES:
        raise UploadError(413, "FILE_TOO_LARGE", "파일은 20MB 이하만 올릴 수 있어요.")
    mime = sniff_mime(raw)
    if mime is None:
        raise UploadError(415, "UNSUPPORTED_TYPE", "JPG, PNG, HEIC, PDF 파일만 올릴 수 있어요.")

    page_count = None
    if mime == "application/pdf":
        try:
            doc = pymupdf.open(stream=raw, filetype="pdf")
        except Exception:
            raise UploadError(400, "BROKEN_PDF", "PDF 파일을 열 수 없어요.")
        plain = raw
        if doc.needs_pass:  # 비밀번호는 여는 데만 쓰고 저장하지 않는다
            pw = (password or "").strip()
            tries = [pw, re.sub(r"[\s.\-/]", "", pw)] if pw else []
            if not any(doc.authenticate(t) for t in tries if t):
                doc.close()
                if pw:
                    raise UploadError(422, "PDF_PASSWORD_WRONG", "비밀번호가 맞지 않아요. 다시 입력해 주세요.")
                raise UploadError(422, "PDF_PASSWORD_REQUIRED", "비밀번호가 걸린 PDF예요. 비밀번호를 입력해 주세요.")
            plain = doc.tobytes(encryption=pymupdf.PDF_ENCRYPT_NONE)
        page_count = doc.page_count
        doc.close()
        if page_count > MAX_PDF_PAGES:
            raise UploadError(413, "TOO_MANY_PAGES", "PDF는 50쪽 이하만 올릴 수 있어요.")
        data, ext = plain, "pdf"
    elif mime == "image/heic":
        try:
            img = Image.open(io.BytesIO(raw)).convert("RGB")
        except Exception:
            raise UploadError(400, "BROKEN_IMAGE", "사진 파일을 열 수 없어요.")
        buf = io.BytesIO()
        img.save(buf, "JPEG", quality=92)
        data, mime, ext = buf.getvalue(), "image/jpeg", "jpg"
    else:
        try:
            Image.open(io.BytesIO(raw)).verify()
        except Exception:
            raise UploadError(400, "BROKEN_IMAGE", "사진 파일을 열 수 없어요.")
        data, ext = raw, ("jpg" if mime == "image/jpeg" else "png")

    if len(data) > MAX_BYTES:
        raise UploadError(413, "FILE_TOO_LARGE", "변환한 파일이 20MB를 넘어요.")
    return PreparedFile(data, mime, ext, page_count, hashlib.sha256(raw).hexdigest())


async def save_upload(
    *, user_id: int, doc_type: str, filename: str | None, raw: bytes,
    consent_document_processing: bool, consent_health_sensitive: bool, user_agent: str | None,
    consent_ai: bool = False, pdf_password: str | None = None,
) -> dict:
    if doc_type not in DOC_TYPES:
        raise UploadError(400, "INVALID_DOC_TYPE", "문서 종류를 다시 선택해 주세요.")
    if not (consent_document_processing and consent_health_sensitive):
        raise UploadError(400, "CONSENT_REQUIRED",
                          "문서 처리 동의와 건강 민감정보 동의를 모두 체크해야 문서를 읽을 수 있어요.")

    f = prepare_file(raw, pdf_password)
    birth = password_birth(pdf_password) if f.data is not raw and f.mime_type == "application/pdf" else None  # 비밀번호로 연 PDF만
    # 진료기록/진단서도 사진으로 올릴 수 있다: PDF면 표 파싱, 사진이면 OCR 경로
    # 글자가 든 PDF만 표 읽기. 스캔한 그림 PDF는 사진과 같이 글자 읽기(OCR)로 보낸다
    track = "B_OCR"
    if f.mime_type == "application/pdf":
        from starlette.concurrency import run_in_threadpool

        from app.services.ocr import pdf_has_text_layer
        from app.services.pdf_table import HistoryWithoutDrugs, extract_records, is_history
        try:  # 심평원 표 형식으로 읽히는 PDF만 표 읽기. 그 밖의 PDF(진단서 등 글자 PDF 포함)는 글자 읽기로 보낸다
            if pdf_has_text_layer(f.data):
                recs = await run_in_threadpool(extract_records, f.data)
                # 12/27: 심평원 처방내역을 '처방전'으로 골라 올려도 진료내역으로 읽는다(전에는 사진처럼 읽어 순번이 먹는 양으로 들어갔다)
                if doc_type == "MEDICAL_RECORD_PDF" or is_history(*recs):
                    track, doc_type = "A_PDF_PARSE", "MEDICAL_RECORD_PDF"
        except HistoryWithoutDrugs:
            raise UploadError(422, "HISTORY_NO_DRUG", "이 진료내역에는 약 이름과 병명이 없어요. 약 안내를 받으시려면 처방전이나 약봉투, 처방내역 PDF를 올려 주세요.")
        except Exception as e:  # noqa: BLE001
            import logging
            logging.getLogger("uvicorn.error").warning("표로 읽지 못한 PDF: %s", type(e).__name__)  # 서류 내용은 남기지 않는다
            track = "B_OCR"

    document_id = uuid.uuid4()
    user_dir = UPLOAD_ROOT / str(user_id)
    user_dir.mkdir(parents=True, exist_ok=True)
    os.chmod(user_dir, 0o700)
    path = user_dir / f"{document_id}.{f.ext}"
    path.write_bytes(f.data)
    os.chmod(path, 0o600)

    try:
        row = await repo.create_document_with_consents(
            document_id=document_id, user_id=user_id, doc_type=doc_type, source_track=track,
            original_filename=os.path.basename(filename or "upload")[:200], mime_type=f.mime_type,
            file_size_bytes=len(f.data), page_count=f.page_count, file_sha256=f.sha256,
            storage_path=str(path), purge_after=datetime.now(timezone.utc) + RETENTION,
            user_agent=(user_agent or "")[:300] or None, consent_ai=consent_ai,
        )
    except Exception as e:
        path.unlink(missing_ok=True)
        if "CONSENT_REQUIRED" in str(e):
            raise UploadError(403, "CONSENT_REQUIRED", "동의가 확인되지 않아 문서를 저장하지 않았어요.")
        raise

    result = {**row, "doc_type": doc_type, "source_track": track,
              "mime_type": f.mime_type, "page_count": f.page_count}
    if track == "B_OCR":  # 사진과 스캔 PDF는 글자 읽기와 품질 판정(DOC-006)
        result.update(await assess_image_quality(document_id, path, user_id))
    else:  # 진료내역 PDF: 이름·생년월일이 적혀 있으면 올리자마자 회원과 비교한다(해시만 저장, 12/25)
        from app.core import config
        from app.services.pii_mask import identity_fp
        with pymupdf.open(stream=f.data, filetype="pdf") as pdf:
            lines = [ln for pg in pdf for ln in pg.get_text().splitlines()]
        await repo.save_patient_fp(document_id, identity_fp(lines, config.SECRET_KEY))
    if birth:  # 서류에 생년월일이 없으면 비밀번호(생년월일)로 회원과 비교한다. 해시만 저장한다
        from app.core import config
        from app.services.pii_mask import birth_fp
        fp, _ = await repo.get_patient_fp(document_id, user_id)
        await repo.save_patient_fp(document_id, birth_fp(fp, birth, config.SECRET_KEY))
    return result


RETAKE_MESSAGES = {
    "TOO_FEW_CHARS": "글자가 거의 읽히지 않았어요. 문서 전체가 화면에 들어오게 다시 찍어 주세요.",
    "LOW_CONFIDENCE": "사진이 흐리거나 어두워 글자를 정확히 읽기 어려워요. 밝은 곳에서 흔들리지 않게 다시 찍어 주세요.",
}


async def assess_image_quality(document_id: uuid.UUID, path: Path, user_id: int | None = None) -> dict:
    """DOC-006: 사진 품질 판단. OCR 원문은 가림(6번) 전이라 저장하지 않는다."""
    from decimal import Decimal

    from starlette.concurrency import run_in_threadpool

    from app.services.ocr import judge_quality, run_ocr_file

    import logging
    import time
    t0 = time.perf_counter()
    try:
        res = await run_in_threadpool(run_ocr_file, str(path))
        logging.getLogger("uvicorn.error").warning("시간: 글자 읽기 %.1f초", time.perf_counter() - t0)
        v = judge_quality(res)
    except Exception:
        await repo.update_ocr_quality(document_id, "FAILED", None, None, "OCR_FAILED")
        return {"status": "FAILED", "quality": None,
                "message": "글자를 읽는 중 문제가 생겼어요. 잠시 뒤 다시 올려 주세요."}

    status = "EXTRACTED" if v.ok else "NEEDS_RETAKE"
    error_code, ocr_raw, mask_counts = v.reason, None, None
    if v.ok:  # 통과한 사진만 가린 원문을 저장한다. 가림 전 원문은 어디에도 남기지 않는다.
        import json
        from app.services.pii_mask import find_residual_pii, mask_lines
        from app.core import config
        from app.services.pii_mask import identity_fp
        fp = identity_fp(res.lines, config.SECRET_KEY)  # 가리기 전 글자로 지문만 만든다(해시만 저장)
        known = []
        if user_id is not None:  # 회원 이름은 이름표를 잘못 읽어도 가린다(12/16 조정용 200명 시험에서 이름 26건이 남음)
            try:
                from tortoise import connections
                u = await connections.get("default").execute_query_dict("SELECT name FROM users WHERE user_id = $1", [user_id])
                known = [u[0]["name"]] if u and u[0].get("name") else []
            except Exception:  # noqa: BLE001
                known = []
        masked, mask_counts = mask_lines(res.lines, known_names=known)
        if find_residual_pii("\n".join(masked)):
            error_code = "PII_RESIDUAL"
        else:
            ocr_raw = json.dumps({"lines": masked, "scores": res.scores,
                                  "mask_counts": mask_counts}, ensure_ascii=False)
    await repo.update_ocr_quality(document_id, status, Decimal(str(v.avg_score)),
                                  v.char_count, error_code, ocr_raw)
    if v.ok and ocr_raw:
        await repo.save_patient_fp(document_id, fp)
    return {
        "status": status,
        "quality": {"ok": v.ok, "reason": v.reason, "avg_confidence": v.avg_score, "char_count": v.char_count, "mask_counts": mask_counts},
        "message": RETAKE_MESSAGES.get(v.reason) if v.reason else None,
    }
