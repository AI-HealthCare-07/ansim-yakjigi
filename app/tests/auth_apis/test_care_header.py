"""12/21 가족·돌봄: X-Care-Subject 머리글로 대상자를 고를 때의 권한 확인과 기록(연결·기록은 가짜로 바꿔 시험)."""
import asyncio
from unittest.mock import AsyncMock, patch

import pytest
from fastapi import HTTPException
from starlette.requests import Request

from app.dependencies.security import current_user_id


def _req(method: str, path: str, subject: str | None):
    headers = [(b"x-care-subject", subject.encode())] if subject is not None else []
    return Request({"type": "http", "method": method, "path": path, "headers": headers, "query_string": b""})


def _run(req, actor=7):
    with patch("app.dependencies.security.config.AUTH_MODE", "jwt"):
        return asyncio.run(current_user_id(req, actor))


def test_no_header_is_self():
    assert _run(_req("GET", "/api/v1/documents/x/guide", None)) == 7


def test_header_self_is_self():
    assert _run(_req("GET", "/api/v1/documents/x/guide", "7")) == 7


def test_bad_header_400():
    with pytest.raises(HTTPException) as e:
        _run(_req("GET", "/api/v1/documents/x/guide", "abc"))
    assert e.value.status_code == 400


def test_no_link_403():
    with patch("app.services.care.active_link", AsyncMock(return_value=None)):
        with pytest.raises(HTTPException) as e:
            _run(_req("GET", "/api/v1/documents/x/guide", "9"))
    assert e.value.status_code == 403


def test_full_link_returns_subject_and_logs():
    link = {"care_link_id": 3, "scope": "FULL", "link_type": "CHILD"}
    log = AsyncMock()
    with patch("app.services.care.active_link", AsyncMock(return_value=link)), patch("app.services.care.log_access", log):
        req = _req("POST", "/api/v1/documents", "9")
        assert _run(req) == 9
    log.assert_awaited_once()
    assert log.await_args.args[:5] == (3, 7, 9, "POST", "서류 올리기")
    assert req.state.care["scope"] == "FULL"


def test_read_only_link_blocks_write():
    link = {"care_link_id": 4, "scope": "GUIDE_READ", "link_type": "SHARE"}
    with patch("app.services.care.active_link", AsyncMock(return_value=link)), patch("app.services.care.log_access", AsyncMock()):
        with pytest.raises(HTTPException) as e:
            _run(_req("POST", "/api/v1/documents/x/guide", "9"))
    assert e.value.status_code == 403 and "읽기" in e.value.detail


def test_full_link_cannot_withdraw_subject():
    link = {"care_link_id": 5, "scope": "FULL", "link_type": "WARD"}
    with patch("app.services.care.active_link", AsyncMock(return_value=link)):
        with pytest.raises(HTTPException) as e:
            _run(_req("POST", "/api/v1/users/me/withdrawal", "9"))
    assert e.value.status_code == 403


def test_care_basic_blocks_chat():
    link = {"care_link_id": 6, "scope": "CARE_BASIC", "link_type": "ASSIST"}
    with patch("app.services.care.active_link", AsyncMock(return_value=link)):
        with pytest.raises(HTTPException) as e:
            _run(_req("POST", "/api/v1/chat/sessions", "9"))
    assert "상담" in e.value.detail
