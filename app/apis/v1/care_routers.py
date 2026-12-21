"""가족·돌봄 등록 API. 모두 로그인한 회원 본인(대상자 선택 머리글과 무관)으로 동작한다."""
from __future__ import annotations

from datetime import date
from typing import Literal

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from app.core import config
from app.dependencies.security import CurrentActorId
from app.services import care

care_router = APIRouter(prefix="/care", tags=["care"])


def _err(e: care.CareError) -> JSONResponse:
    return JSONResponse(status_code=e.status, content={"code": e.code, "detail": e.message})


def _demo_block() -> JSONResponse | None:
    if config.AUTH_MODE == "demo":
        return JSONResponse(status_code=403, content={"code": "DEMO_MODE", "detail": "시연 모드에서는 가족 등록을 할 수 없어요."})
    return None


class LinkBody(BaseModel):
    link_type: Literal["CHILD", "WARD", "ASSIST"]
    relation: str = Field(max_length=20)
    birth_date: date
    gender: Literal["M", "F", "OTHER"]
    name: str | None = Field(None, max_length=20)
    attest: bool = False
    phone_auth_demo: bool = False
    health_scope_attest: bool = False
    guardianship_end: date | None = None
    signature_path: str | None = Field(None, max_length=20000)
    landline_demo: bool = False
    facility_type: Literal["PHARMACY", "HEALTH_CENTER", "CLINIC"] | None = None
    facility_name: str | None = Field(None, max_length=40)
    facility_phone: str | None = Field(None, max_length=20)
    notify_phone: str | None = Field(None, max_length=20)


@care_router.post("/links", status_code=201)
async def create_link(uid: CurrentActorId, body: LinkBody, request: Request):
    """자녀(만 14세 미만)·피후견인·휴대폰 없는 가족을 등록한다."""
    if (blocked := _demo_block()):
        return blocked
    try:
        out = await care.create_managed_link(uid, care.LinkRequest(**body.model_dump()),
                                             request.headers.get("user-agent"))
    except care.CareError as e:
        return _err(e)
    return JSONResponse(status_code=201, content=out)


class CodeBody(BaseModel):
    scope: Literal["GUIDE_READ", "SCHEDULE_READ"]


@care_router.post("/share-codes", status_code=201)
async def make_share_code(uid: CurrentActorId, body: CodeBody):
    """(본인) 가족에게 알려 줄 함께 보기 번호를 만든다. 10분 동안 한 번 쓸 수 있다."""
    if (blocked := _demo_block()):
        return blocked
    try:
        return JSONResponse(status_code=201, content=await care.create_share_code(uid, body.scope))
    except care.CareError as e:
        return _err(e)


class AcceptBody(BaseModel):
    subject_login: str = Field(max_length=40)   # 대상자의 휴대전화번호 또는 이메일
    code: str = Field(max_length=10)
    relation: str = Field("가족", max_length=20)


@care_router.post("/share-codes/accept", status_code=201)
async def accept_share_code(uid: CurrentActorId, body: AcceptBody, request: Request):
    """(가족) 대상자에게 받은 함께 보기 번호로 연결한다."""
    if (blocked := _demo_block()):
        return blocked
    try:
        out = await care.accept_share_code(uid, body.subject_login, body.code, body.relation,
                                           request.headers.get("user-agent"))
    except care.CareError as e:
        return _err(e)
    return JSONResponse(status_code=201, content=out)


def _iso(rows: list[dict]) -> list[dict]:
    return [{k: (v.isoformat() if hasattr(v, "isoformat") else v) for k, v in r.items()} for r in rows]


@care_router.get("/links")
async def my_links(uid: CurrentActorId):
    """내가 돌보는 사람(managing)과 나를 함께 보는 사람(viewers)."""
    return {"managing": _iso(await care.list_managing(uid)), "viewers": _iso(await care.list_viewers(uid))}


@care_router.delete("/links/{link_id}")
async def revoke_link(uid: CurrentActorId, link_id: int, report: str | None = None):
    """연결 해제. 등록한 사람 또는 대상자 본인이 할 수 있다. report 가 있으면 잘못된 등록 신고로 기록한다."""
    if report is not None and not (1 <= len(report.strip()) <= 200):
        return JSONResponse(status_code=422, content={"code": "CARE_REPORT_INVALID", "detail": "신고 사유를 200자 안으로 적어 주세요."})
    try:
        return await care.revoke(uid, link_id, report)
    except care.CareError as e:
        return _err(e)
    except RuntimeError:
        return JSONResponse(status_code=503, content={"code": "SERVER_NOT_READY",
                                                      "detail": "서버 설정이 끝나지 않아 지금은 처리할 수 없어요."})


class SubjectUpdateBody(BaseModel):
    birth_date: date
    gender: Literal["M", "F", "OTHER"]
    name: str | None = Field(None, max_length=20)


@care_router.patch("/subjects/{subject_id}")
async def update_subject(uid: CurrentActorId, subject_id: int, body: SubjectUpdateBody):
    """이분 정보 고치기(이름·성별·생년월일). 등록한 보호자만, 로그인 없는 이분만."""
    try:
        return await care.update_subject(uid, subject_id, body.birth_date, body.gender, body.name)
    except care.CareError as e:
        return _err(e)


@care_router.get("/my-access-logs")
async def my_access_logs(uid: CurrentActorId):
    """나의 기록을 본 사람과 한 일(본인 계정)."""
    return {"logs": _iso(await care.recent_access(uid, uid))}


@care_router.get("/subjects/{subject_id}/access-logs")
async def access_logs(uid: CurrentActorId, subject_id: int):
    """최근에 본 사람과 한 일. 대상자 본인 또는 법정대리인·후견인만 볼 수 있다."""
    try:
        return {"logs": _iso(await care.recent_access(uid, subject_id))}
    except care.CareError as e:
        return _err(e)


@care_router.get("/subjects/{subject_id}/documents")
async def subject_documents(uid: CurrentActorId, subject_id: int):
    """대상자의 서류 목록. 연결된 가족만 볼 수 있다."""
    if subject_id != uid and not await care.active_link(uid, subject_id):
        return JSONResponse(status_code=403, content={"code": "CARE_FORBIDDEN", "detail": "볼 수 있는 연결이 없어요."})
    return {"documents": _iso(await care.subject_documents(subject_id))}
