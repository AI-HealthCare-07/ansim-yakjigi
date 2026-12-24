"""홈 화면에 추가(12/24): 설정 파일과 아이콘이 있고, 정해 둔 파일만 내준다."""

import asyncio
import json
from pathlib import Path

import pytest
from fastapi import HTTPException

from app.apis.v1.home_routers import ICON_DIR, ICONS, MANIFEST, icon, manifest

ROOT = Path(__file__).resolve().parents[3]


def test_manifest_points_to_existing_icons():
    body = json.loads(asyncio.run(manifest()).body)
    assert body["start_url"] == "/app" and body["display"] == "standalone" and body["short_name"] == "복약이"
    assert all((ICON_DIR / i["src"].rsplit("/", 1)[1]).is_file() for i in MANIFEST["icons"])
    assert all((ICON_DIR / n).read_bytes()[:4] == b"\x89PNG" for n in ICONS)


def test_only_listed_icons_are_served():
    assert asyncio.run(icon("icon-192.png")).media_type == "image/png"
    for bad in ("../review.html", "review.html", ".env"):
        with pytest.raises(HTTPException):
            asyncio.run(icon(bad))


def test_page_links_manifest_and_router_is_registered():
    html = (ROOT / "app/static/review.html").read_text(encoding="utf-8")
    assert "/api/v1/home/manifest.json" in html and "홈 화면에 추가하기" in html
    assert "include_router(home_router)" in (ROOT / "app/apis/v1/__init__.py").read_text(encoding="utf-8")
