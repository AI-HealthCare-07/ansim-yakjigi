from fastapi import HTTPException, status
from tortoise.transactions import in_transaction

from app.core.utils.security import hash_password, verify_password
from app.dtos.users import PasswordChangeRequest, UserUpdateRequest
from app.models.users import User
from app.repositories.user_repository import UserRepository
from app.services.auth import AuthService
from app.services.recovery import recovery_code


class UserManageService:
    def __init__(self):
        self.repo = UserRepository()
        self.auth_service = AuthService()

    async def update_user(self, user: User, data: UserUpdateRequest) -> User:
        if data.email:
            data.email = str(data.email).lower()
            await self.auth_service.check_email_exists(data.email)
        async with in_transaction():
            await self.repo.update_instance(user=user, data=data.model_dump(exclude_none=True))
            await user.refresh_from_db()
        return user

    async def change_password(self, user: User, data: PasswordChangeRequest) -> str:
        if not user.hashed_password or not verify_password(data.current_password, user.hashed_password):
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="지금 쓰는 비밀번호가 맞지 않아요.")
        if verify_password(data.password, user.hashed_password):
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="지금 비밀번호와 다른 비밀번호를 정해 주세요.")
        user.hashed_password = hash_password(data.password)
        await user.save(update_fields=["hashed_password"])
        return recovery_code(user.id, user.hashed_password)

    async def show_recovery_code(self, user: User, current_password: str) -> str:
        if not user.hashed_password or not verify_password(current_password, user.hashed_password):
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="지금 쓰는 비밀번호가 맞지 않아요.")
        return recovery_code(user.id, user.hashed_password)
