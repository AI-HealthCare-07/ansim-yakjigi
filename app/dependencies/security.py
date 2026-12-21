from typing import Annotated

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.core import config
from app.models.users import User
from app.repositories.user_repository import UserRepository
from app.services.jwt import JwtService

security = HTTPBearer()
_optional_bearer = HTTPBearer(auto_error=False)

DEMO_USER_ID = 1  # AUTH_MODE=demo 일 때만 쓰는 고정 시연 사용자


async def get_request_user(credential: Annotated[HTTPAuthorizationCredentials, Depends(security)]) -> User:
    token = credential.credentials
    verified = JwtService().verify_jwt(token=token, token_type="access")
    user_id = verified.payload["user_id"]
    user = await UserRepository().get_user(user_id)
    if not user:
        raise HTTPException(detail="Authenticate Failed.", status_code=status.HTTP_401_UNAUTHORIZED)
    return user


CARE_HEADER = "X-Care-Subject"  # 가족·돌봄 대상자를 고르고 그 사람의 기록을 다룰 때 보내는 대상자 번호


async def current_actor_id(
    credential: Annotated[HTTPAuthorizationCredentials | None, Depends(_optional_bearer)] = None,
) -> int:
    """로그인한 회원 본인의 번호(가족·돌봄 대상자 선택과 무관). 가족·돌봄 등록 API가 쓴다.

    AUTH_MODE=demo 이면 고정 사용자(1), 그 외(jwt)에는 Authorization 토큰의 사용자를 확인한다.
    토큰이 없거나 틀리면 401, 비활성 계정이면 423.
    """
    if config.AUTH_MODE == "demo":
        return DEMO_USER_ID
    if credential is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="로그인이 필요해요.")
    verified = JwtService().verify_jwt(token=credential.credentials, token_type="access")
    user = await UserRepository().get_user(verified.payload["user_id"])
    if not user:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Authenticate Failed.")
    if not user.is_active:
        raise HTTPException(status_code=status.HTTP_423_LOCKED, detail="비활성화된 계정입니다.")
    return int(user.id)


async def current_user_id(
    request: Request,
    actor_id: Annotated[int, Depends(current_actor_id)],
) -> int:
    """문서·검토·안내·질문 API가 쓰는 '기록 주인' 번호.

    X-Care-Subject 머리글이 없으면 로그인한 회원 본인. 있으면 가족·돌봄 연결과 권한 범위를 확인한 뒤
    대상자 번호를 돌려주고, 열람·수정 기록을 남긴다. 권한 밖이면 403.
    """
    raw = request.headers.get(CARE_HEADER)
    request.state.care = None
    if not raw or config.AUTH_MODE == "demo":
        return actor_id
    try:
        subject_id = int(raw)
    except ValueError:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="대상자 번호가 올바르지 않아요.")
    if subject_id == actor_id:
        return actor_id
    from app.services import care, care_scope
    link = await care.active_link(actor_id, subject_id)
    if not link:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN,
                            detail="이분의 기록을 볼 수 있는 연결이 없거나 기한이 지났어요.")
    ok, reason = care_scope.allowed(link["scope"], request.method, request.url.path)
    if not ok:
        msg = {"CARE_SELF_ONLY": "이 일은 본인만 할 수 있어요.", "CARE_NO_CHAT": "상담은 본인 계정에서만 할 수 있어요.",
               "CARE_NO_AI": "AI 사용은 본인(또는 법정대리인·후견인)만 정할 수 있어요.",
               "CARE_READ_ONLY": "함께 보기는 읽기만 할 수 있어요."}.get(reason, "허락받은 범위 밖이에요.")
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=msg)
    request.state.care = {"link_id": int(link["care_link_id"]), "scope": link["scope"], "actor_id": actor_id,
                          "subject_id": subject_id, "link_type": link["link_type"]}
    label = care_scope.action_label(request.method, request.url.path)
    if label:
        await care.log_access(int(link["care_link_id"]), actor_id, subject_id, request.method, label)
    return subject_id


CurrentUserId = Annotated[int, Depends(current_user_id)]
CurrentActorId = Annotated[int, Depends(current_actor_id)]
