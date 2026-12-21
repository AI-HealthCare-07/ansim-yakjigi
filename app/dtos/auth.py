from datetime import date
from typing import Annotated

from pydantic import AfterValidator, BaseModel, EmailStr, Field, model_validator

from app.models.users import Gender
from app.core.validators import normalize_phone, validate_birthday, validate_password

Phone = Annotated[str, Field(max_length=20), AfterValidator(normalize_phone)]


class SignUpRequest(BaseModel):
    """이메일과 휴대전화번호 중 하나로 가입한다(12/20). 전화번호는 문자 인증 없이 받는다(시연용)."""

    email: Annotated[EmailStr | None, Field(None, max_length=40)]
    phone: Phone | None = None
    password: Annotated[str, Field(min_length=8), AfterValidator(validate_password)]
    name: Annotated[str, Field(max_length=20)]
    gender: Gender
    birth_date: Annotated[date, AfterValidator(validate_birthday)]

    @model_validator(mode="after")
    def _one_login_id(self):
        if bool(self.email) == bool(self.phone):
            raise ValueError("이메일과 휴대전화번호 중 하나를 골라 입력해 주세요.")
        return self


class LoginRequest(BaseModel):
    """이메일 또는 휴대전화번호 중 하나로 로그인한다."""

    email: EmailStr | None = None
    phone: Phone | None = None
    password: Annotated[str, Field(min_length=8)]

    @model_validator(mode="after")
    def _one_login_id(self):
        if bool(self.email) == bool(self.phone):
            raise ValueError("이메일과 휴대전화번호 중 하나를 골라 입력해 주세요.")
        return self


class LoginResponse(BaseModel):
    access_token: str


class TokenRefreshResponse(LoginResponse): ...
