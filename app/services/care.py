"""가족·돌봄 등록 서비스. 입력 검사(순수 함수)와 DB 처리.

유형
- CHILD : 만 14세 미만 자녀. 법정대리인 동의 + 보호자 본인인증(시연용). 권한 FULL
- WARD  : 성년후견이 개시된 성인. 후견인 동의 + 후견인 본인인증(시연용). 후견 범위에 의료·건강 포함 확인. 권한 FULL
- ASSIST: 휴대폰이 없는 만 14세 이상. 본인 화면 서명 동의(+ 집 전화 확인·단골 기관 대면 확인은 시연용). 권한 CARE_BASIC, 6개월
- SHARE : 본인 계정이 있는 사람. 본인이 만든 함께 보기 번호로 연결. 읽기 전용, 1년
대상자 기록은 대상자 users 행에 쌓인다(CHILD·WARD·ASSIST는 로그인 없는 관리 대상 is_managed).
"""
from __future__ import annotations

import hashlib
import re
import secrets
from dataclasses import dataclass
from datetime import date, datetime, timedelta

from app.core import config
from app.core.validators import normalize_phone

TERMS_VERSION = "care-v1.0-2026-12-21"

LIMITS = {"CHILD": 10, "WARD": 3, "ASSIST": 5, "SHARE": 5}
EXPIRE_DAYS = {"ASSIST": 182, "SHARE": 365}
CONSENT_TYPE = {"CHILD": "CARE_LEGAL_REP", "WARD": "CARE_GUARDIAN", "ASSIST": "CARE_SELF", "SHARE": "CARE_SELF"}
CONSENT_BY = {"CHILD": "LEGAL_REP", "WARD": "GUARDIAN", "ASSIST": "SELF", "SHARE": "SELF"}
SCOPE = {"CHILD": "FULL", "WARD": "FULL", "ASSIST": "CARE_BASIC"}
METHOD = {"CHILD": "PHONE_AUTH_DEMO", "WARD": "PHONE_AUTH_DEMO", "ASSIST": "SIGNATURE", "SHARE": "SHARE_CODE"}
CODE_TTL_MIN = 10
CODE_MAX_FAILS = 5

CHILD_RELATIONS = ("부모", "후견인")
WARD_RELATIONS = ("성년후견인", "한정후견인", "특정후견인", "임의후견인")
ASSIST_RELATIONS = ("자녀", "배우자", "형제자매", "손자녀", "기타 가족")
FACILITY_TYPES = ("PHARMACY", "HEALTH_CENTER", "CLINIC")


class _WrongCode(Exception):
    """함께 보기 번호가 틀림(거래를 되돌린 뒤 틀린 횟수만 따로 저장한다)."""


class CareError(Exception):
    def __init__(self, code: str, message: str, status: int = 400):
        super().__init__(message)
        self.code, self.message, self.status = code, message, status


def _today() -> date:
    return datetime.now(config.TIMEZONE).date()


def _day_start(d: date) -> datetime:
    return datetime(d.year, d.month, d.day, tzinfo=config.TIMEZONE)


def age_on(birth: date, today: date) -> int:
    """만 나이."""
    return today.year - birth.year - ((today.month, today.day) < (birth.month, birth.day))


def _digits(s: str | None, lo: int, hi: int, code: str, msg: str) -> str | None:
    if not s:
        return None
    d = re.sub(r"[^0-9]", "", s)
    if not (lo <= len(d) <= hi):
        raise CareError(code, msg)
    return d


@dataclass
class LinkRequest:
    link_type: str
    relation: str
    birth_date: date
    gender: str
    name: str | None = None
    attest: bool = False                 # 자격(법정대리인·후견인·본인 동의) 확인 체크
    phone_auth_demo: bool = False        # CHILD·WARD: 등록자 본인인증(시연용) 완료
    health_scope_attest: bool = False    # WARD: 후견 범위에 의료·건강 결정 포함 확인
    guardianship_end: date | None = None  # WARD: 후견 종료일(있으면)
    signature_path: str | None = None    # ASSIST: 화면 서명 획
    landline_demo: bool = False          # ASSIST: 집 전화 확인(시연용) 완료
    facility_type: str | None = None
    facility_name: str | None = None
    facility_phone: str | None = None
    notify_phone: str | None = None


def validate_link(req: LinkRequest, today: date | None = None) -> dict:
    """등록 요청 검사. 통과하면 DB에 넣을 값(dict)을 돌려준다. 어긋나면 CareError."""
    today = today or _today()
    t = req.link_type
    if t not in ("CHILD", "WARD", "ASSIST"):
        raise CareError("CARE_TYPE", "등록 유형을 선택해 주세요.")
    if not req.attest:
        raise CareError("CARE_ATTEST", "자격 확인에 체크해 주세요.")
    if req.gender not in ("M", "F", "OTHER"):
        raise CareError("CARE_GENDER", "성별을 선택해 주세요.")
    if req.birth_date > today:
        raise CareError("CARE_BIRTH", "생년월일을 확인해 주세요.")
    age = age_on(req.birth_date, today)
    name = (req.name or "").strip()[:20] or None

    out: dict = {"link_type": t, "scope": SCOPE[t], "consent_by": CONSENT_BY[t], "consent_method": METHOD[t],
                 "birth_year": req.birth_date.year, "gender": req.gender, "name": name, "expires_at": None,
                 "signature_path": None, "landline_check": None, "facility_type": None, "facility_name": None,
                 "facility_phone": None, "notify_phone": None}

    if t == "CHILD":
        if req.relation not in CHILD_RELATIONS:
            raise CareError("CARE_RELATION", "관계를 선택해 주세요.")
        if age >= 14:
            raise CareError("CARE_CHILD_AGE", "만 14세 이상은 본인이 직접 가입하고, 가족은 '함께 보기'로 연결해 주세요.")
        if not req.phone_auth_demo:
            raise CareError("CARE_AUTH", "보호자 본인인증을 먼저 해 주세요.")
    elif t == "WARD":
        if req.relation not in WARD_RELATIONS:
            raise CareError("CARE_RELATION", "후견 종류를 선택해 주세요.")
        if age < 19:
            raise CareError("CARE_WARD_AGE", "미성년자는 '자녀 등록'으로 등록해 주세요.")
        if not req.health_scope_attest:
            raise CareError("CARE_WARD_SCOPE", "후견 범위에 의료·건강 관련 결정이 포함된 경우에만 등록할 수 있어요.")
        if not req.phone_auth_demo:
            raise CareError("CARE_AUTH", "후견인 본인인증을 먼저 해 주세요.")
        if req.guardianship_end:
            if req.guardianship_end <= today:
                raise CareError("CARE_WARD_END", "후견이 끝난 경우에는 등록할 수 없어요.")
            out["expires_at"] = _day_start(req.guardianship_end)
    else:  # ASSIST
        if req.relation not in ASSIST_RELATIONS:
            raise CareError("CARE_RELATION", "관계를 선택해 주세요.")
        if age < 14:
            raise CareError("CARE_ASSIST_AGE", "만 14세 미만은 '자녀 등록'으로 등록해 주세요.")
        sig = (req.signature_path or "").strip()
        if not (20 <= len(sig) <= 20000) or not re.fullmatch(r"[MLQCZmlqcz0-9.,\- ]+", sig):
            raise CareError("CARE_SIGNATURE", "본인이 화면에 직접 서명해 주세요.")
        out["signature_path"] = sig
        out["landline_check"] = "DEMO_CONFIRMED" if req.landline_demo else None
        out["expires_at"] = _day_start(today + timedelta(days=EXPIRE_DAYS["ASSIST"]))
        if req.facility_name or req.facility_phone:
            if req.facility_type not in FACILITY_TYPES:
                raise CareError("CARE_FACILITY", "단골 기관 종류를 선택해 주세요.")
            fname = (req.facility_name or "").strip()[:40]
            if not fname:
                raise CareError("CARE_FACILITY", "단골 기관 이름을 적어 주세요.")
            out["facility_type"] = req.facility_type
            out["facility_name"] = fname
            out["facility_phone"] = _digits(req.facility_phone, 8, 11, "CARE_FACILITY_PHONE",
                                            "기관 전화번호를 확인해 주세요. 예: 02-123-4567")
        if req.notify_phone:
            try:
                out["notify_phone"] = normalize_phone(req.notify_phone)
            except ValueError:
                raise CareError("CARE_NOTIFY_PHONE", "알림 받을 가족의 휴대전화번호를 확인해 주세요.")
    out["relation"] = req.relation
    if not name:  # 12/21: 대리인과 기록 주인이 헷갈리지 않게 이름을 꼭 받는다
        raise CareError("CARE_NAME", "이분의 이름을 입력해 주세요.")
    return out


def validate_subject_update(link_type: str, birth_date: date, gender: str, name: str | None,
                            today: date | None = None) -> dict:
    """이분 정보 고치기(12/21, 개인정보 보호법 제36조 정정). 등록 유형의 나이 조건을 다시 확인한다."""
    today = today or _today()
    if link_type not in ("CHILD", "WARD", "ASSIST"):
        raise CareError("CARE_UPDATE_TYPE", "함께 보기로 연결된 분의 정보는 그분 본인 계정에서 고쳐야 해요.", 403)
    if gender not in ("M", "F", "OTHER"):
        raise CareError("CARE_GENDER", "성별을 선택해 주세요.")
    if birth_date > today:
        raise CareError("CARE_BIRTH", "생년월일을 확인해 주세요.")
    age = age_on(birth_date, today)
    if link_type == "CHILD" and age >= 14:
        raise CareError("CARE_CHILD_AGE", "고친 생년월일로는 만 14세 이상이에요. 만 14세 이상은 본인이 직접 가입하고 '함께 보기'로 연결해 주세요.")
    if link_type == "WARD" and age < 19:
        raise CareError("CARE_WARD_AGE", "고친 생년월일로는 미성년자예요. 미성년자는 '자녀 등록'으로 다시 등록해 주세요.")
    if link_type == "ASSIST" and age < 14:
        raise CareError("CARE_ASSIST_AGE", "고친 생년월일로는 만 14세 미만이에요. '자녀 등록'으로 다시 등록해 주세요.")
    nm = (name or "").strip()[:20]
    if not nm:
        raise CareError("CARE_NAME", "이분의 이름을 입력해 주세요.")
    return {"birth_year": birth_date.year, "gender": gender, "name": nm}


async def update_subject(manager_id: int, subject_id: int, birth_date: date, gender: str, name: str | None) -> dict:
    """등록한 보호자만, 로그인 없는 이분(is_managed)의 이름·성별·출생 연도를 고친다. 고친 일은 열람·수정 기록에 남긴다."""
    link = await active_link(manager_id, subject_id)
    if not link:
        raise CareError("CARE_NOT_FOUND", "이분의 정보를 고칠 수 있는 연결이 없어요.", 404)
    v = validate_subject_update(link["link_type"], birth_date, gender, name)
    rows = await _conn().execute_query_dict(
        "UPDATE users SET name = $2, gender = $3, birth_year = $4 WHERE user_id = $1 AND is_managed RETURNING user_id",
        [subject_id, v["name"], v["gender"], v["birth_year"]])
    if not rows:
        raise CareError("CARE_UPDATE_TYPE", "본인 계정이 있는 분의 정보는 그분 본인이 고쳐야 해요.", 403)
    await log_access(link["care_link_id"], manager_id, subject_id, "PATCH", "이분 정보 고치기")
    return {"updated": True, **v}


def turned_14(birth_year: int, today: date | None = None) -> bool:
    """출생 연도만 저장하므로, 올해 만 14세가 되는 해부터 '본인 계정 전환' 안내를 띄운다."""
    today = today or _today()
    return today.year - birth_year >= 14


def hash_code(code: str) -> str:
    return hashlib.sha256(f"care-share:{code}".encode()).hexdigest()


def new_code() -> str:
    return f"{secrets.randbelow(10**6):06d}"


# ---------------------------------------------------------------- DB


def _conn():
    from tortoise import connections
    return connections.get("default")


async def _count_active(tx, manager_id: int, link_type: str) -> int:
    rows = await tx.execute_query_dict(
        "SELECT count(*) AS n FROM care_links WHERE manager_user_id = $1 AND link_type = $2 AND status = 'ACTIVE'",
        [manager_id, link_type])
    return int(rows[0]["n"])


async def _consent(tx, subject_id: int, actor_id: int, consent_type: str, user_agent: str | None) -> None:
    await tx.execute_query_dict(
        "INSERT INTO consent_logs (user_id, consent_type, action, terms_version, channel, user_agent, actor_user_id) "
        "VALUES ($1, $2, 'AGREE', $3, 'CARE', $4, $5)",
        [subject_id, consent_type, TERMS_VERSION, (user_agent or "")[:300], actor_id])


async def create_managed_link(manager_id: int, req: LinkRequest, user_agent: str | None = None) -> dict:
    """CHILD·WARD·ASSIST 등록: 로그인 없는 대상자 계정을 만들고 연결·동의를 기록한다."""
    v = validate_link(req)
    from tortoise.transactions import in_transaction
    async with in_transaction() as tx:
        if await _count_active(tx, manager_id, v["link_type"]) >= LIMITS[v["link_type"]]:
            raise CareError("CARE_LIMIT", f"이 유형은 최대 {LIMITS[v['link_type']]}명까지 등록할 수 있어요.")
        u = await tx.execute_query_dict(
            "INSERT INTO users (email, phone, password_hash, birth_year, name, gender, is_managed) "
            "VALUES (NULL, NULL, NULL, $1, $2, $3, true) RETURNING user_id",
            [v["birth_year"], v["name"], v["gender"]])
        subject_id = int(u[0]["user_id"])
        r = await tx.execute_query_dict(
            "INSERT INTO care_links (manager_user_id, subject_user_id, link_type, relation, scope, consent_by, "
            "consent_method, attested_at, expires_at, landline_check, facility_type, facility_name, facility_phone, "
            "notify_phone, signature_path) VALUES ($1,$2,$3,$4,$5,$6,$7,now(),$8,$9,$10,$11,$12,$13,$14) "
            "RETURNING care_link_id",
            [manager_id, subject_id, v["link_type"], v["relation"], v["scope"], v["consent_by"], v["consent_method"],
             v["expires_at"], v["landline_check"], v["facility_type"], v["facility_name"], v["facility_phone"],
             v["notify_phone"], v["signature_path"]])
        await _consent(tx, subject_id, manager_id, CONSENT_TYPE[v["link_type"]], user_agent)
        await _consent(tx, subject_id, manager_id, "HEALTH_SENSITIVE", user_agent)
    return {"care_link_id": int(r[0]["care_link_id"]), "subject_user_id": subject_id,
            "notify_sent": bool(v["notify_phone"]), "demo": True}


async def create_share_code(subject_id: int, scope: str) -> dict:
    """본인 계정에서 함께 보기 번호를 만든다(10분). 이전에 만든 쓰지 않은 번호는 폐기한다."""
    if scope not in ("GUIDE_READ", "SCHEDULE_READ"):
        raise CareError("CARE_SCOPE", "보여 줄 범위를 선택해 주세요.")
    code = new_code()
    from tortoise.transactions import in_transaction
    async with in_transaction() as tx:
        m = await tx.execute_query_dict("SELECT is_managed FROM users WHERE user_id = $1", [subject_id])
        if not m or m[0]["is_managed"]:
            raise CareError("CARE_SELF_ONLY", "본인 계정에서만 만들 수 있어요.", 403)
        await tx.execute_query_dict(
            "UPDATE care_share_codes SET used_at = now() WHERE subject_user_id = $1 AND used_at IS NULL", [subject_id])
        await tx.execute_query_dict(
            "INSERT INTO care_share_codes (subject_user_id, code_hash, scope, expires_at) "
            f"VALUES ($1, $2, $3, now() + interval '{CODE_TTL_MIN} minutes')",
            [subject_id, hash_code(code), scope])
    return {"code": code, "expires_in_minutes": CODE_TTL_MIN, "scope": scope}


async def accept_share_code(manager_id: int, subject_login: str, code: str, relation: str,
                            user_agent: str | None = None) -> dict:
    """가족이 대상자의 휴대전화번호(또는 이메일)와 함께 보기 번호를 넣어 연결한다."""
    login = (subject_login or "").strip()
    code = re.sub(r"[^0-9]", "", code or "")
    if len(code) != 6:
        raise CareError("CARE_CODE", "함께 보기 번호 6자리를 입력해 주세요.")
    relation = (relation or "").strip()[:20] or "가족"
    from tortoise.transactions import in_transaction
    wrong = None
    try:
        async with in_transaction() as tx:
            if "@" in login:
                s = await tx.execute_query_dict("SELECT user_id FROM users WHERE lower(email) = lower($1)", [login])
            else:
                try:
                    s = await tx.execute_query_dict("SELECT user_id FROM users WHERE phone = $1", [normalize_phone(login)])
                except ValueError:
                    s = []
            if not s:
                raise CareError("CARE_CODE", "번호가 맞지 않거나 시간이 지났어요. 본인에게 새 번호를 받아 주세요.")
            subject_id = int(s[0]["user_id"])
            if subject_id == manager_id:
                raise CareError("CARE_SELF", "본인을 등록할 수는 없어요.")
            c = await tx.execute_query_dict(
                "SELECT care_share_code_id, code_hash, scope, failed_attempts FROM care_share_codes "
                "WHERE subject_user_id = $1 AND used_at IS NULL AND expires_at > now() ORDER BY created_at DESC LIMIT 1",
                [subject_id])
            if not c:
                raise CareError("CARE_CODE", "번호가 맞지 않거나 시간이 지났어요. 본인에게 새 번호를 받아 주세요.")
            row = c[0]
            if not secrets.compare_digest(row["code_hash"], hash_code(code)):
                wrong = (int(row["care_share_code_id"]), int(row["failed_attempts"]) + 1)
                raise _WrongCode
            # 이미 연결된 사이면 다시 연결하지 않는다(12/23 시험 Q44: 같은 사람끼리 두 번 연결하면 고유 색인 위반으로 503)
            await tx.execute_query_dict(
                "UPDATE care_links SET status = 'EXPIRED' WHERE manager_user_id = $1 AND subject_user_id = $2 "
                "AND status = 'ACTIVE' AND expires_at IS NOT NULL AND expires_at <= now()", [manager_id, subject_id])
            dup = await tx.execute_query_dict(
                "SELECT 1 FROM care_links WHERE manager_user_id = $1 AND subject_user_id = $2 AND status = 'ACTIVE'",
                [manager_id, subject_id])
            if dup:
                raise CareError("CARE_EXISTS", "이미 이분과 연결되어 있어요. [가족·돌봄] 목록에서 확인해 주세요.", 409)
            if await _count_active(tx, manager_id, "SHARE") >= LIMITS["SHARE"]:
                raise CareError("CARE_LIMIT", f"함께 보기는 최대 {LIMITS['SHARE']}명까지 연결할 수 있어요.")
            viewers = await tx.execute_query_dict(
                "SELECT count(*) AS n FROM care_links WHERE subject_user_id = $1 AND link_type = 'SHARE' AND status = 'ACTIVE'",
                [subject_id])
            if int(viewers[0]["n"]) >= LIMITS["SHARE"]:
                raise CareError("CARE_LIMIT", "한 사람을 함께 볼 수 있는 가족은 최대 5명이에요.")
            await tx.execute_query_dict("UPDATE care_share_codes SET used_at = now() WHERE care_share_code_id = $1",
                                        [row["care_share_code_id"]])
            r = await tx.execute_query_dict(
                "INSERT INTO care_links (manager_user_id, subject_user_id, link_type, relation, scope, consent_by, "
                "consent_method, attested_at, expires_at) VALUES ($1,$2,'SHARE',$3,$4,'SELF','SHARE_CODE',now(),"
                f"now() + interval '{EXPIRE_DAYS['SHARE']} days') RETURNING care_link_id",
                [manager_id, subject_id, relation, row["scope"]])
            await _consent(tx, subject_id, None, "CARE_SELF", user_agent)
    except _WrongCode:
        # 틀린 횟수는 연결 시도가 취소되어도 남겨야 한다(거래 밖에서 따로 저장). 5번 틀리면 번호를 폐기한다.
        await _conn().execute_query_dict(
            "UPDATE care_share_codes SET failed_attempts = $2, used_at = CASE WHEN $3 THEN now() ELSE used_at END "
            "WHERE care_share_code_id = $1", [wrong[0], wrong[1], wrong[1] >= CODE_MAX_FAILS])
        raise CareError("CARE_CODE", "번호가 맞지 않거나 시간이 지났어요. 본인에게 새 번호를 받아 주세요.") from None
    return {"care_link_id": int(r[0]["care_link_id"]), "subject_user_id": subject_id, "scope": row["scope"]}


async def expire_links() -> None:
    """기한이 지난 연결을 끝낸다(목록 조회·권한 확인 때 함께 실행)."""
    await _conn().execute_query_dict(
        "UPDATE care_links SET status = 'EXPIRED' WHERE status = 'ACTIVE' AND expires_at IS NOT NULL AND expires_at <= now()")


async def active_link(manager_id: int, subject_id: int) -> dict | None:
    rows = await _conn().execute_query_dict(
        "SELECT care_link_id, link_type, scope FROM care_links WHERE manager_user_id = $1 AND subject_user_id = $2 "
        "AND status = 'ACTIVE' AND (expires_at IS NULL OR expires_at > now())", [manager_id, subject_id])
    return rows[0] if rows else None


async def log_access(link_id: int, actor_id: int, subject_id: int, method: str, action: str) -> None:
    await _conn().execute_query_dict(
        "INSERT INTO care_access_logs (care_link_id, actor_user_id, subject_user_id, method, action) "
        "VALUES ($1, $2, $3, $4, $5)", [link_id, actor_id, subject_id, method, action])


async def list_managing(manager_id: int) -> list[dict]:
    """내가 등록한(돌보는) 사람 목록."""
    await expire_links()
    rows = await _conn().execute_query_dict(
        "SELECT l.care_link_id, l.subject_user_id, l.link_type, l.relation, l.scope, l.expires_at, l.created_at, "
        "l.facility_type, l.facility_name, l.facility_phone, l.landline_check, u.name, u.birth_year, u.gender "
        "FROM care_links l JOIN users u ON u.user_id = l.subject_user_id "
        "WHERE l.manager_user_id = $1 AND l.status = 'ACTIVE' ORDER BY l.created_at", [manager_id])
    for r in rows:
        r["needs_self_account"] = r["link_type"] == "CHILD" and turned_14(int(r["birth_year"]))
        r["in_person_pending"] = bool(r["facility_name"])
    return rows


async def list_viewers(subject_id: int) -> list[dict]:
    """'지금 나를 함께 보는 사람' 목록(본인 계정)."""
    await expire_links()
    return await _conn().execute_query_dict(
        "SELECT l.care_link_id, l.link_type, l.relation, l.scope, l.expires_at, l.created_at, "
        "coalesce(m.name, '이름 없음') AS manager_name FROM care_links l JOIN users m ON m.user_id = l.manager_user_id "
        "WHERE l.subject_user_id = $1 AND l.status = 'ACTIVE' ORDER BY l.created_at", [subject_id])


async def recent_access(viewer_id: int, subject_id: int, limit: int = 50) -> list[dict]:
    """'최근에 본 사람과 한 일'. 대상자 본인, 또는 그 대상자를 FULL로 관리하는 사람만 볼 수 있다."""
    if viewer_id != subject_id:
        link = await active_link(viewer_id, subject_id)
        if not link or link["scope"] != "FULL":
            raise CareError("CARE_FORBIDDEN", "볼 수 있는 기록이 없어요.", 403)
    return await _conn().execute_query_dict(
        "SELECT a.action, a.created_at, coalesce(m.name, '이름 없음') AS actor_name FROM care_access_logs a "
        "LEFT JOIN users m ON m.user_id = a.actor_user_id WHERE a.subject_user_id = $1 "
        "ORDER BY a.created_at DESC LIMIT $2", [subject_id, max(1, min(limit, 200))])


async def revoke(actor_id: int, link_id: int, report: str | None = None) -> dict:
    """연결 해제. 관리자 또는 대상자 본인이 할 수 있다.
    관리 대상자(로그인 없음)를 마지막 관리자가 해제하면 대상자 기록을 모두 지운다(파일 경로 반환)."""
    from tortoise.transactions import in_transaction
    from app.services.doc_delete import _pepper
    pepper = _pepper()
    paths: list[str] = []
    async with in_transaction() as tx:
        rows = await tx.execute_query_dict(
            "SELECT l.manager_user_id, l.subject_user_id, u.is_managed FROM care_links l "
            "JOIN users u ON u.user_id = l.subject_user_id WHERE l.care_link_id = $1 AND l.status = 'ACTIVE'", [link_id])
        if not rows or actor_id not in (rows[0]["manager_user_id"], rows[0]["subject_user_id"]):
            raise CareError("CARE_NOT_FOUND", "연결을 찾을 수 없어요.", 404)
        subject_id, managed = int(rows[0]["subject_user_id"]), bool(rows[0]["is_managed"])
        await tx.execute_query_dict(
            "UPDATE care_links SET status = 'REVOKED', revoked_at = now(), revoked_by = $2 WHERE care_link_id = $1",
            [link_id, actor_id])
        if report:  # 12/21 잘못된 등록 신고: 연결은 지우지 않고(상태만 해제) 신고 기록을 남겨 운영자가 확인한다
            await tx.execute_query_dict(
                "INSERT INTO care_access_logs (care_link_id, actor_user_id, subject_user_id, method, action) "
                "VALUES ($1, $2, $3, 'REPORT', $4)",
                [link_id, actor_id, subject_id, "잘못된 등록 신고: " + report.strip()[:200]])
        deleted = False
        if managed:
            left = await tx.execute_query_dict(
                "SELECT count(*) AS n FROM care_links WHERE subject_user_id = $1 AND status = 'ACTIVE'", [subject_id])
            if int(left[0]["n"]) == 0:
                await tx.execute_query_dict("SELECT set_config('app.hash_pepper', $1, true)", [pepper])
                r = await tx.execute_query_dict("SELECT fn_withdraw_user($1) AS p", [subject_id])
                paths = (r[0]["p"] if r else None) or []
                deleted = True
    if paths:
        from app.services.doc_delete import _unlink
        _unlink(paths)
    return {"revoked": True, "subject_deleted": deleted}


async def delete_orphans_of(tx, manager_id: int) -> list[str]:
    """회원 탈퇴 트랜잭션 안에서: 이 회원만 관리하던 관리 대상자(로그인 없음)와 그 기록을 지운다.
    app.hash_pepper 가 같은 트랜잭션에 설정되어 있어야 한다. 지울 파일 경로를 돌려준다."""
    conn = tx
    rows = await conn.execute_query_dict(
        "SELECT l.subject_user_id FROM care_links l JOIN users u ON u.user_id = l.subject_user_id "
        "WHERE l.manager_user_id = $1 AND l.status = 'ACTIVE' AND u.is_managed AND NOT EXISTS ("
        "  SELECT 1 FROM care_links o WHERE o.subject_user_id = l.subject_user_id AND o.status = 'ACTIVE' "
        "  AND o.manager_user_id <> $1)", [manager_id])
    paths: list[str] = []
    for r in rows:
        out = await conn.execute_query_dict("SELECT fn_withdraw_user($1) AS p", [int(r["subject_user_id"])])
        paths += (out[0]["p"] if out else None) or []
    return paths


async def subject_documents(subject_id: int) -> list[dict]:
    """대상자의 서류 목록(가족이 대상자를 고른 뒤 안내서·시간표를 열 때 쓴다)."""
    return await _conn().execute_query_dict(
        "SELECT document_id::text AS document_id, doc_type, status, hospital_name, visit_date, created_at "
        "FROM documents WHERE user_id = $1 ORDER BY created_at DESC LIMIT 50", [subject_id])
