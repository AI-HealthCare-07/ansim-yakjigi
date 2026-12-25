"""글자 읽기가 드문 글자를 비슷한 글자로 읽은 약 이름을 찾는다(2026-12-25). 예: 솝튼정→손튼정, 이리퀵정→이리퀴정, 칼퀀스정→칼권스정.

이름 길이가 같고, 글자 하나에서 자음·모음 하나만 다른 유통 품목만 고른다. 용량이 적혀 있으면 용량도 같아야 하고, 성분이 적혀 있으면 성분도 같아야 한다.
비슷한 이름의 다른 약일 수 있으므로 자동으로 확정하지 않는다. 하나뿐일 때 미리 골라 두고 이용자가 확인한다.
"""
from __future__ import annotations

import re

_UNIT = [(re.compile(r"밀리그[램람]|㎎|mg", re.I), "mg"), (re.compile(r"마이크로그[램람]|㎍|mcg|μg", re.I), "mcg"), (re.compile(r"(?<!밀리)(?<!크로)그[램람]"), "g"), (re.compile(r"밀리리터|㎖|ml", re.I), "ml")]


def split_name(name: str) -> tuple[str, str, str]:
    """'칼퀀스정100밀리그램(아칼라…)' → ('칼퀀스정', '100mg', '아칼라…')."""
    n = re.sub(r"\s+", "", name or "")
    m = re.match(r"^([^(（]*)[(（]?([^)）]*)", n)
    head, ingr = (m.group(1), m.group(2)) if m else (n, "")
    for rx, to in _UNIT:
        head = rx.sub(to, head)
    d = re.search(r"\d[\d./]*(?:mg|mcg|g|ml|%)?", head)
    return (head[: d.start()] + re.sub(r"^(?:mg|mcg|g|ml|%)", "", head[d.end():]) if d else head), (d.group(0) if d else ""), re.sub(r"[^가-힣A-Za-z]", "", ingr)


def _jamo(ch: str) -> tuple[int, int, int] | None:
    c = ord(ch) - 0xAC00
    return (c // 588, c % 588 // 28, c % 28) if 0 <= c < 11172 else None


def one_off(a: str, b: str) -> bool:
    """길이가 같고 글자 하나의 자모 하나만 다른지."""
    if len(a) != len(b) or a == b:
        return False
    diff = [(x, y) for x, y in zip(a, b, strict=True) if x != y]
    if len(diff) != 1:
        return False
    x, y = _jamo(diff[0][0]), _jamo(diff[0][1])
    return bool(x and y and sum(p != q for p, q in zip(x, y, strict=True)) == 1)


def _same_ingr(a: str, b: str) -> bool:
    k = min(len(a), len(b), 4)
    return k >= 3 and a[:k] == b[:k]


class Catalog:
    """유통 중인 약 이름 목록. 이름 길이와 첫머리로 나누어 둔다."""

    def __init__(self, rows: list[tuple[str, str]]):
        self.by_len: dict[int, list] = {}
        self.names: set[str] = set()
        for seq, name in rows:
            base, dose, ingr = split_name(name)
            if len(base) >= 3:
                self.by_len.setdefault(len(base), []).append((base, dose, ingr, seq))
                self.names.add(base)

    def find(self, name: str) -> tuple[list[str], bool]:
        """(품목번호들, 미리 골라도 되는지)."""
        base, dose, ingr = split_name(name)
        if len(base) < 3 or base in self.names:  # 같은 이름이 있으면 잘못 읽은 것이 아니다
            return [], False
        hit = [(b, d, i, s) for b, d, i, s in self.by_len.get(len(base), []) if one_off(base, b)
               and (not dose or not d or dose == d) and (not ingr or not i or _same_ingr(ingr, i))]
        exact = [h for h in hit if dose and h[1] == dose] or hit
        proof = len(base) >= 5 or bool(dose and exact and exact[0][1] == dose) or bool(ingr and exact and exact[0][2])
        return [h[3] for h in exact][:3], len(exact) == 1 and proof
