"""가족·돌봄 등록의 권한 범위 규칙(순수 함수). 요청 경로·방법으로 허용 여부를 정한다.

- FULL       : 아동(CHILD)·피후견인(WARD). 대상자 기록 전체 관리. 계정 탈퇴·건강정보 동의 철회·가족 등록은 대신 못 함
- CARE_BASIC : 휴대폰 없는 성인(ASSIST). 서류 올리기·확인, 안내서·시간표. 상담(대화)·AI 사용은 못 함
- GUIDE_READ : 함께 보기(SHARE). 안내서·시간표 읽기만
- SCHEDULE_READ: 함께 보기(SHARE). 시간표 읽기만
"""
from __future__ import annotations

import re

API = "/api/v1"

# 누구의 권한이든 대신 할 수 없는 경로(본인 계정 일)
_NEVER = (
    re.compile(rf"^{API}/users/me(/|$)"),
    re.compile(rf"^{API}/auth/"),
    re.compile(rf"^{API}/care(/|$)"),
)
_AI_CONSENT = re.compile(rf"^{API}/documents/[^/]+/ai-consent$")
_CHAT = re.compile(rf"^{API}/chat(/|$)")
_DOC_DELETE = re.compile(rf"^{API}/documents/[^/]+$")  # privacy_router: DELETE /documents/{id}
_SCHEDULE_GET = re.compile(rf"^{API}/documents/[^/]+/schedule$")
_GUIDE_GET = re.compile(rf"^{API}/documents/[^/]+/(guide|guide/easy|schedule|items)$")
_MEMBER_INFO = re.compile(rf"^{API}/documents/member-info$")
_DRUG_SEARCH = re.compile(rf"^{API}/drugs/search$")

SCOPES = ("FULL", "CARE_BASIC", "GUIDE_READ", "SCHEDULE_READ")


def allowed(scope: str, method: str, path: str) -> tuple[bool, str]:
    """(허용 여부, 거부 이유 코드). 거부 이유는 화면 안내 문구를 고르는 데 쓴다."""
    m = method.upper()
    p = path.rstrip("/") or path
    if scope not in SCOPES:
        return False, "CARE_SCOPE_UNKNOWN"
    if any(r.match(p) for r in _NEVER):
        return False, "CARE_SELF_ONLY"
    if scope == "FULL":
        return True, ""
    if scope == "CARE_BASIC":
        if _CHAT.match(p):
            return False, "CARE_NO_CHAT"
        if _AI_CONSENT.match(p):
            return False, "CARE_NO_AI"
        return True, ""
    # 읽기 전용(함께 보기)
    if m not in ("GET", "HEAD"):
        return False, "CARE_READ_ONLY"
    if _MEMBER_INFO.match(p) or _DRUG_SEARCH.match(p):
        return True, ""
    if scope == "SCHEDULE_READ":
        return (True, "") if _SCHEDULE_GET.match(p) else (False, "CARE_OUT_OF_SCOPE")
    return (True, "") if _GUIDE_GET.match(p) else (False, "CARE_OUT_OF_SCOPE")


def ai_allowed(scope: str) -> bool:
    """대상자 서류에 AI(국외 이전)를 켤 수 있는지. 법정대리인·후견인(FULL)만 가능."""
    return scope == "FULL"


_ACTION_LABELS = (
    (re.compile(rf"^{API}/documents$"), "POST", "서류 올리기"),
    (re.compile(rf"^{API}/documents/[^/]+/items(/.*)?$"), "PATCH", "약 정보 고치기"),
    (re.compile(rf"^{API}/documents/[^/]+/confirmation$"), "PUT", "약 확인 완료"),
    (re.compile(rf"^{API}/documents/[^/]+/guide(/easy)?$"), "GET", "안내서 보기"),
    (re.compile(rf"^{API}/documents/[^/]+/guide(/easy)?$"), "POST", "안내서 만들기"),
    (re.compile(rf"^{API}/documents/[^/]+/schedule$"), "GET", "복약 시간표 보기"),
    (re.compile(rf"^{API}/documents/[^/]+/schedule$"), "POST", "복약 시간표 만들기"),
    (re.compile(rf"^{API}/documents/[^/]+/items$"), "GET", "약 목록 보기"),
    (re.compile(rf"^{API}/documents/[^/]+$"), "DELETE", "서류 지우기"),
)


def action_label(method: str, path: str) -> str | None:
    """열람·수정 기록에 남길 이름. 기록할 필요 없는 요청(회원 정보 조회 등)은 None."""
    m = method.upper()
    p = path.rstrip("/") or path
    for rx, mm, label in _ACTION_LABELS:
        if mm == m and rx.match(p):
            return label
    if m not in ("GET", "HEAD"):
        return "기타 변경"
    return None
