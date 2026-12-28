from fastapi.exceptions import HTTPException
from pydantic import EmailStr
from starlette import status
from tortoise.transactions import in_transaction

from app.dtos.auth import LoginRequest, PasswordResetRequest, SignUpRequest
from app.models.users import User
from app.repositories.user_repository import UserRepository
from app.services import recovery
from app.services.jwt import JwtService
from app.core.jwt.tokens import AccessToken, RefreshToken
from app.core.utils.security import hash_password, verify_password


class AuthService:
    def __init__(self):
        self.user_repo = UserRepository()
        self.jwt_service = JwtService()

    async def signup(self, data: SignUpRequest) -> User:
        # 이메일 또는 휴대전화번호 중 하나로 가입한다(DTO에서 하나만 오도록 검사함)
        email = str(data.email).lower() if data.email else None
        phone = data.phone or None
        if email:
            await self.check_email_exists(email)
        if phone:
            await self.check_phone_exists(phone)

        # 유저 생성
        async with in_transaction():
            user = await self.user_repo.create_user(
                email=email,
                phone=phone,
                hashed_password=hash_password(data.password),  # 해시화된 비밀번호를 사용
                name=data.name,
                gender=data.gender,
                birth_year=data.birth_date.year,  # 생년월일 전체는 저장하지 않는다(최소 수집)
            )

            return user

    async def authenticate(self, data: LoginRequest) -> User:
        # 이메일 또는 휴대전화번호로 사용자 조회
        if data.phone:
            user = await self.user_repo.get_user_by_phone(data.phone)
            fail = "휴대전화번호 또는 비밀번호가 올바르지 않습니다."
        else:
            user = await self.user_repo.get_user_by_email(str(data.email).lower())
            fail = "이메일 또는 비밀번호가 올바르지 않습니다."
        if not user:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=fail)

        # 비밀번호 검증
        if not user.hashed_password or not verify_password(data.password, user.hashed_password):
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=fail)

        # 활성 사용자 체크
        if not user.is_active:
            raise HTTPException(status_code=status.HTTP_423_LOCKED, detail="비활성화된 계정입니다.")

        return user

    async def reset_password(self, data: PasswordResetRequest) -> str:
        """복구 번호가 맞으면 새 비밀번호로 바꾸고 새 복구 번호를 돌려준다. 가입 여부를 알 수 없게 실패 문구는 하나로 쓴다."""
        login_id = data.phone or str(data.email).lower()
        if recovery.too_many_fails(login_id):
            raise HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail="여러 번 틀려 잠시 막았어요. 한 시간 뒤에 다시 시도해 주세요.")
        user = await (self.user_repo.get_user_by_phone(data.phone) if data.phone else self.user_repo.get_user_by_email(login_id))
        if not user or not user.is_active or not user.hashed_password or not recovery.code_matches(user.id, user.hashed_password, data.recovery_code):
            recovery.note_fail(login_id)
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="아이디나 복구 번호가 맞지 않아요. 가장 최근에 받은 복구 번호인지 확인해 주세요.")
        user.hashed_password = hash_password(data.password)
        await user.save(update_fields=["hashed_password"])
        recovery.clear_fails(login_id)
        return recovery.recovery_code(user.id, user.hashed_password)

    async def login(self, user: User) -> dict[str, AccessToken | RefreshToken]:
        await self.user_repo.update_last_login(user.id)
        return self.jwt_service.issue_jwt_pair(user)

    async def check_email_exists(self, email: str | EmailStr) -> None:
        if await self.user_repo.exists_by_email(email):
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="이미 사용중인 이메일입니다.")

    async def check_phone_exists(self, phone: str) -> None:
        if await self.user_repo.exists_by_phone(phone):
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="이미 가입된 휴대전화번호입니다.")
