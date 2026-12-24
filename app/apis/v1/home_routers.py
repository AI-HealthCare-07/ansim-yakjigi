"""홈 화면에 추가(12/24): 아이콘으로 열면 주소창 없이 앱처럼 보이게 하는 설정 파일과 아이콘을 내준다.

nginx가 /api/ 만 넘기므로 이 아래에 둔다. 로그인 전에 브라우저가 읽는 공개 파일이라 인증이 없다. 개인정보는 들어 있지 않다.
"""

from pathlib import Path

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse, JSONResponse

home_router = APIRouter(prefix="/home", tags=["home"], include_in_schema=False)

ICON_DIR = Path(__file__).resolve().parents[2] / "static" / "icons"
ICONS = ("icon-180.png", "icon-192.png", "icon-512.png", "icon-mask-512.png")
MANIFEST = {
    "id": "/app",
    "name": "안심 약지기 - 복약이",
    "short_name": "복약이",
    "description": "처방전이나 약봉투를 올리면 주의할 점과 복용할 시간을 알려 드립니다.",
    "lang": "ko",
    "start_url": "/app",
    "scope": "/",
    "display": "standalone",
    "background_color": "#FFFDE0",
    "theme_color": "#FFFDE0",
    "icons": [
        {"src": "/api/v1/home/icon-192.png", "sizes": "192x192", "type": "image/png"},
        {"src": "/api/v1/home/icon-512.png", "sizes": "512x512", "type": "image/png"},
        {"src": "/api/v1/home/icon-mask-512.png", "sizes": "512x512", "type": "image/png", "purpose": "maskable"},
    ],
}


@home_router.get("/manifest.json")
async def manifest() -> JSONResponse:
    return JSONResponse(MANIFEST, media_type="application/manifest+json", headers={"Cache-Control": "no-cache"})


@home_router.get("/{name}")
async def icon(name: str) -> FileResponse:
    if name not in ICONS:  # 정해 둔 아이콘 말고는 내주지 않는다
        raise HTTPException(status_code=404, detail="없는 파일이에요.")
    return FileResponse(ICON_DIR / name, media_type="image/png", headers={"Cache-Control": "public, max-age=86400"})
