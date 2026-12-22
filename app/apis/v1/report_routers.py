"""이용자 신고 API(12/22): 의약품 정보 오류 신고, 서비스 불편 신고.

- 신고한 사람은 로그인한 회원 본인(가족·돌봄 대상자를 보고 있어도 본인 이름으로 접수).
- 의약품 부작용 신고는 받지 않는다. 화면에서 의약품안전나라 '국내이상사례보고(일반인)'로 안내한다.
- 남발을 막기 위해 하루 5건까지, 같은 내용은 하루 1번만 받는다.
"""
from __future__ import annotations

import uuid
from typing import Literal

from fastapi import APIRouter
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from tortoise import connections

from app.dependencies.security import CurrentActorId

report_router = APIRouter(prefix="/reports", tags=["reports"])

DAILY_LIMIT = 5
STATUS_LABEL = {"RECEIVED": "접수", "CHECKED": "확인 중", "FIXED": "수정함", "NOT_ERROR": "원문과 같음"}
KIND_LABEL = {"DRUG_INFO": "의약품 정보 오류 신고", "SERVICE": "서비스 불편 신고"}


class ReportBody(BaseModel):
    kind: Literal["DRUG_INFO", "SERVICE"]
    screen: Literal["GUIDE", "EASY", "SCHEDULE", "CHAT", "OTHER"] = "OTHER"
    content: str = Field(min_length=5, max_length=1000)
    document_id: uuid.UUID | None = None
    item_seq: str | None = Field(None, pattern=r"^[0-9]{6,12}$")
    drug_name: str | None = Field(None, max_length=100)


def _err(status: int, code: str, msg: str) -> JSONResponse:
    return JSONResponse(status_code=status, content={"code": code, "detail": msg})


SQL_DOC_OK = """
SELECT 1 FROM documents d
 WHERE d.document_id = $1
   AND (d.user_id = $2 OR EXISTS (SELECT 1 FROM care_links l
         WHERE l.manager_user_id = $2 AND l.subject_user_id = d.user_id AND l.status = 'ACTIVE'))
"""
SQL_TODAY = """
SELECT count(*) AS n, count(*) FILTER (WHERE content = $2) AS same
  FROM user_reports WHERE user_id = $1 AND created_at >= date_trunc('day', now())
"""
SQL_INSERT = """
INSERT INTO user_reports (user_id, kind, screen, document_id, item_seq, drug_name, content)
VALUES ($1, $2, $3, $4, $5, $6, $7) RETURNING report_id, status, created_at
"""
SQL_MINE = """
SELECT report_id, kind, screen, drug_name, content, status, created_at, updated_at
  FROM user_reports WHERE user_id = $1 ORDER BY created_at DESC LIMIT 50
"""


@report_router.post("", status_code=201)
async def create_report(uid: CurrentActorId, body: ReportBody):
    text = " ".join(body.content.split())
    if len(text) < 5:
        return _err(400, "REPORT_SHORT", "내용을 5자 이상 적어 주세요.")
    if body.kind == "SERVICE" and (body.item_seq or body.document_id):
        return _err(400, "REPORT_KIND", "서비스 불편 신고에는 약·서류 정보를 붙이지 않아요.")
    db = connections.get("default")
    today = (await db.execute_query_dict(SQL_TODAY, [uid, text]))[0]
    if int(today["same"]):
        return _err(409, "REPORT_DUP", "같은 내용을 오늘 이미 보내 주셨어요.")
    if int(today["n"]) >= DAILY_LIMIT:
        return _err(429, "REPORT_LIMIT", f"신고는 하루 {DAILY_LIMIT}건까지 받아요. 내일 다시 보내 주세요.")
    doc = body.document_id
    if doc and not await db.execute_query_dict(SQL_DOC_OK, [doc, uid]):
        doc = None  # 내 서류(또는 돌보는 가족의 서류)가 아니면 서류 연결 없이 접수한다
    row = (await db.execute_query_dict(
        SQL_INSERT, [uid, body.kind, body.screen, doc, body.item_seq, body.drug_name, text]))[0]
    return JSONResponse(status_code=201, content={
        "report_id": int(row["report_id"]), "status": row["status"], "status_label": STATUS_LABEL[row["status"]]})


@report_router.get("/mine")
async def my_reports(uid: CurrentActorId):
    rows = await connections.get("default").execute_query_dict(SQL_MINE, [uid])
    return {"reports": [{
        "report_id": int(r["report_id"]), "kind": r["kind"], "kind_label": KIND_LABEL[r["kind"]],
        "screen": r["screen"], "drug_name": r["drug_name"], "content": r["content"],
        "status": r["status"], "status_label": STATUS_LABEL[r["status"]],
        "created_at": r["created_at"].isoformat(), "updated_at": r["updated_at"].isoformat()} for r in rows]}
