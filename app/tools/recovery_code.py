"""운영자용: 복구 번호를 받은 적 없는 회원의 복구 번호를 서버 안에서 확인한다(12/28).

실행: docker compose exec fastapi uv run --no-sync python -m app.tools.recovery_code
서버에 접속할 수 있는 운영자만 쓸 수 있고, 웹에서는 부를 수 없다. 다른 회원의 번호는 본인임을 확인한 뒤에만 알려 준다.
"""
import asyncio

from tortoise import Tortoise

from app.core.validators import normalize_phone
from app.core.db.databases import TORTOISE_ORM
from app.models.users import User
from app.repositories.user_repository import UserRepository
from app.services.recovery import recovery_code


def _mask(user) -> str:
    v = user.email or user.phone or ""
    return v[:2] + "***" + v[v.index("@"):] if "@" in v else "***" + v[-4:]


async def ask():
    """아이디를 받거나, 그냥 Enter를 누르면 최근에 로그인한 회원에서 고른다. 그만두면 None."""
    repo = UserRepository()
    while True:
        text = input("가입한 휴대전화번호나 이메일 (모르면 그냥 Enter, 그만두려면 q): ").strip()
        if text.lower() == "q":
            return None
        if not text:
            users = await User.filter(hashed_password__not_isnull=True, last_login__not_isnull=True).order_by("-last_login").limit(10)
            for i, u in enumerate(users, 1):
                print(f"  {i}. {u.name} / {_mask(u)} / 마지막 로그인 {u.last_login:%m월 %d일}")
            pick = input("번호를 고르세요 (없으면 Enter): ").strip()
            if pick.isdigit() and 1 <= int(pick) <= len(users):
                return users[int(pick) - 1]
            continue
        if "@" in text:
            user = await repo.get_user_by_email(text.lower())
        else:
            try:
                user = await repo.get_user_by_phone(normalize_phone(text))
            except ValueError:
                print("휴대전화번호는 01012345678처럼, 이메일은 @까지 넣어 주세요.")
                continue
        if user:
            return user
        print("이 아이디로 가입한 회원이 없어요. 휴대전화번호와 이메일 중 다른 것으로 다시 넣어 보세요.")


async def main() -> None:
    await Tortoise.init(config=TORTOISE_ORM)
    try:
        user = await ask()
        if user and not user.hashed_password:
            print("가족이 등록한 회원이라 비밀번호가 없어요.")
        elif user:
            print(f"로그인 아이디: {user.email or user.phone}")
            print("복구 번호:", recovery_code(user.id, user.hashed_password))
    except (EOFError, KeyboardInterrupt):
        print("\n그만두었어요.")
    finally:
        await Tortoise.close_connections()


if __name__ == "__main__":
    asyncio.run(main())
