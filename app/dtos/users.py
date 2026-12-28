from datetime import date, datetime
from typing import Annotated

from pydantic import AfterValidator, BaseModel, EmailStr, Field

from app.core.validators import validate_password
from app.dtos.base import BaseSerializerModel
from app.models.users import Gender


def _birth_year_14(v: int | None) -> int | None:
    """정정(12/21): 출생 연도만 저장하므로 연도 기준으로 만 14세 이상인지 본다."""
    if v is not None and v > date.today().year - 14:
        raise ValueError("만 14세 이상만 직접 가입할 수 있어요. 출생 연도를 확인해 주세요.")
    return v


class UserUpdateRequest(BaseModel):
    """내 정보 고치기(개인정보 보호법 제36조 정정 요구). 보낸 항목만 바꾼다."""

    name: Annotated[str | None, Field(None, min_length=2, max_length=20)]
    email: Annotated[
        EmailStr | None,
        Field(None, max_length=40),
    ]
    birth_year: Annotated[int | None, Field(None, ge=1900, le=2100, description="출생 연도(예: 1960)"), AfterValidator(_birth_year_14)]
    gender: Annotated[
        Gender | None,
        Field(None, description="'M', 'F' 또는 'OTHER'"),
    ]


class PasswordChangeRequest(BaseModel):
    """로그인한 회원이 지금 비밀번호를 확인하고 바꾼다(12/28). 새 비밀번호 규칙은 가입할 때와 같다."""

    current_password: Annotated[str, Field(min_length=1, max_length=128)]
    password: Annotated[str, Field(min_length=8, max_length=128), AfterValidator(validate_password)]


class RecoveryCodeRequest(BaseModel):
    current_password: Annotated[str, Field(min_length=1, max_length=128)]


class UserInfoResponse(BaseSerializerModel):
    id: int
    name: str
    email: str | None = None
    phone: str | None = None
    birth_year: int
    gender: Gender | None = None
    created_at: datetime
