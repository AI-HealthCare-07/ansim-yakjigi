"""비밀번호를 잊었을 때 쓰는 복구 번호 12자리(12/28).

문자·이메일 본인 확인이 연결되어 있지 않아, 가입할 때 보여 준 번호를 아는 사람만 비밀번호를 다시 정할 수 있게 한다.
- 번호는 저장하지 않는다. 서버 비밀값과 지금 비밀번호의 해시로 그때그때 계산한다(DB만으로는 번호를 알 수 없다).
- 비밀번호가 바뀌면 번호도 바뀐다. 한 번 쓴 번호는 다시 쓸 수 없다.
"""
from __future__ import annotations

import hashlib
import hmac
import re
import time

from app.core import config

DIGITS = 12
MAX_FAILS, WINDOW_SEC = 10, 3600
_fails: dict[str, list[float]] = {}


def recovery_code(user_id: int, hashed_password: str) -> str:
    mac = hmac.new(config.SECRET_KEY.encode(), f"password-recovery:{user_id}:{hashed_password}".encode(), hashlib.sha256).digest()
    n = f"{int.from_bytes(mac, 'big') % 10**DIGITS:0{DIGITS}d}"
    return "-".join(n[i:i + 4] for i in range(0, DIGITS, 4))


def code_matches(user_id: int, hashed_password: str, given: str) -> bool:
    want = recovery_code(user_id, hashed_password).replace("-", "")
    return hmac.compare_digest(want, re.sub(r"\D", "", given or ""))


def too_many_fails(login_id: str) -> bool:
    """같은 아이디로 한 시간에 10번 틀리면 잠시 막는다."""
    now = time.time()
    left = [t for t in _fails.get(login_id, []) if now - t < WINDOW_SEC]
    if left:
        _fails[login_id] = left
    else:
        _fails.pop(login_id, None)
    return len(left) >= MAX_FAILS


def note_fail(login_id: str) -> None:
    if len(_fails) > 10_000:
        _fails.clear()
    _fails.setdefault(login_id, []).append(time.time())


def clear_fails(login_id: str) -> None:
    _fails.pop(login_id, None)
