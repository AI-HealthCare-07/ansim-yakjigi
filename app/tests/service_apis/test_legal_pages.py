from httpx import ASGITransport, AsyncClient
from tortoise.contrib.test import TestCase

from app.main import app


class TestLegalPages(TestCase):
    async def test_privacy_and_terms_are_public(self):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
            p = await c.get("/privacy")
            t = await c.get("/terms")
        assert p.status_code == 200 and "개인정보 처리방침" in p.text
        assert "poohmom735@gmail.com" in p.text and "2026년 12월 24일" in p.text
        assert t.status_code == 200 and "이용약관" in t.text
        assert "[결정 필요]" not in p.text and "[확인 필요]" not in p.text
