"""12/20 휴대전화번호 가입·로그인 시험."""

import pytest
from httpx import ASGITransport, AsyncClient
from starlette import status
from tortoise.contrib.test import TestCase

from app.core.validators import normalize_phone
from app.main import app

BASE = {"password": "Password123!", "name": "전화테스터", "gender": "F", "birth_date": "1952-04-04"}


@pytest.mark.parametrize(
    "raw",
    ["010-1234-5678", "01012345678", "010 1234 5678", "+82 10-1234-5678", "+821012345678"],
)
def test_normalize_phone_ok(raw):
    assert normalize_phone(raw) == "01012345678"


def test_normalize_phone_old_prefix():
    assert normalize_phone("011-123-4567") == "0111234567"


@pytest.mark.parametrize("raw", ["", "02-123-4567", "010-12-34", "abc", "0101234567890"])
def test_normalize_phone_bad(raw):
    with pytest.raises(ValueError):
        normalize_phone(raw)


class TestPhoneLoginAPI(TestCase):
    async def _client(self):
        return AsyncClient(transport=ASGITransport(app=app), base_url="http://test")

    async def test_signup_and_login_by_phone(self):
        async with await self._client() as c:
            r = await c.post("/api/v1/auth/signup", json={**BASE, "phone": "010-2222-3333"})
            assert r.status_code == status.HTTP_201_CREATED
            # 하이픈 없이 넣어도 같은 번호로 로그인된다
            ok = await c.post("/api/v1/auth/login", json={"phone": "01022223333", "password": BASE["password"]})
            assert ok.status_code == status.HTTP_200_OK
            assert "access_token" in ok.json()
            bad = await c.post("/api/v1/auth/login", json={"phone": "010-2222-3333", "password": "Wrong123!x"})
            assert bad.status_code == status.HTTP_400_BAD_REQUEST
            assert "휴대전화번호" in bad.json()["detail"]

    async def test_duplicate_phone_409(self):
        async with await self._client() as c:
            await c.post("/api/v1/auth/signup", json={**BASE, "phone": "010-4444-5555"})
            dup = await c.post("/api/v1/auth/signup", json={**BASE, "phone": "+82 10 4444 5555"})
        assert dup.status_code == status.HTTP_409_CONFLICT

    async def test_signup_needs_exactly_one_id(self):
        async with await self._client() as c:
            none = await c.post("/api/v1/auth/signup", json=BASE)
            both = await c.post(
                "/api/v1/auth/signup", json={**BASE, "email": "both@example.com", "phone": "010-6666-7777"}
            )
        assert none.status_code == status.HTTP_400_BAD_REQUEST
        assert both.status_code == status.HTTP_400_BAD_REQUEST

    async def test_login_needs_exactly_one_id(self):
        async with await self._client() as c:
            r = await c.post(
                "/api/v1/auth/login",
                json={"email": "a@example.com", "phone": "010-1111-2222", "password": "Password123!"},
            )
        assert r.status_code == status.HTTP_400_BAD_REQUEST

    async def test_bad_phone_format(self):
        async with await self._client() as c:
            r = await c.post("/api/v1/auth/signup", json={**BASE, "phone": "02-123-4567"})
        assert r.status_code == status.HTTP_400_BAD_REQUEST

    async def test_email_signup_still_works(self):
        async with await self._client() as c:
            r = await c.post("/api/v1/auth/signup", json={**BASE, "email": "still@example.com"})
            assert r.status_code == status.HTTP_201_CREATED
            ok = await c.post("/api/v1/auth/login", json={"email": "still@example.com", "password": BASE["password"]})
        assert ok.status_code == status.HTTP_200_OK
