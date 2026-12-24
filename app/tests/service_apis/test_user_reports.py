"""12/22 이용자 신고: 입력 규칙과 배치(화면 아래 링크 3곳, 계정 메뉴 고객센터), 부작용은 저장하지 않음."""
from pathlib import Path

import pytest
from pydantic import ValidationError

from app.apis.v1.report_routers import DAILY_LIMIT, ReportBody


def _src(p):
    return Path(p).read_text(encoding="utf-8")


def test_body_accepts_drug_info():
    b = ReportBody(kind="DRUG_INFO", screen="GUIDE", content="보관 방법이 원문과 달라요", item_seq="200808876")
    assert b.item_seq == "200808876"


@pytest.mark.parametrize("bad", [
    {"kind": "AE", "content": "약 먹고 두드러기가 났어요"},        # 부작용은 받지 않는다(의약품안전나라로 안내)
    {"kind": "SERVICE", "content": "짧음"},                        # 5자 미만
    {"kind": "SERVICE", "content": "가" * 1001},                   # 1,000자 초과
    {"kind": "DRUG_INFO", "content": "번호가 이상해요", "item_seq": "abc"},
    {"kind": "DRUG_INFO", "content": "화면이 이상해요", "screen": "ADMIN"},
])
def test_body_rejects(bad):
    with pytest.raises(ValidationError):
        ReportBody(**bad)


def test_daily_limit_is_small():
    assert DAILY_LIMIT == 5


def test_router_registered_and_patch_cascade():
    assert "include_router(report_router)" in _src("app/apis/v1/__init__.py")
    patch = _src("infra/db/patches/20261222_user_reports.sql")
    assert "REFERENCES users (user_id) ON DELETE CASCADE" in patch  # 탈퇴하면 신고도 지운다
    assert "'AE'" not in patch
    assert "user_reports" in _src("infra/db/schema.sql")


def test_placement():
    html = _src("app/static/review.html")
    for scr in ("GUIDE", "SCHEDULE", "CHAT"):
        assert f'repLink("{scr}")' in html               # 화면 아래 작은 링크(의약품 정보 오류만)
    assert 'aria-label="내 정보와 고객센터 열기"' in html and "고객센터</div>" in html and 'onclick="repMenu()"' in html  # 서비스 불편은 계정 메뉴 안에서만
    assert "국내이상사례보고(일반인)" in html and "1644-6223" in html
