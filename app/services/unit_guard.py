"""단위 검사(12/18): 쉬운 말로 바꾼 글의 '숫자+단위'가 원문과 다르면 버린다.

12/18 새벽 평가에서 씬지로이드 용법을 ㎍→mg(1000배)로 바꾼 오류를 숫자 검사가 놓쳤다
(숫자는 원문에 있고 단위만 바뀜). 그래서 숫자와 단위를 한 쌍으로 비교한다.
  - ㎍·µg·μg·mcg·마이크로그램 → μg, ㎎·밀리그램 → mg, ㎖·ml·밀리리터 → mL 처럼 같은 단위로 맞춘다.
  - '25-400㎍'처럼 범위는 앞 숫자에도 단위를 붙인다.
  - 결과의 (숫자, 단위) 쌍이 원문에 없거나, 원문에 없는 단위가 나오면 불일치로 본다.
애매하면 버리는 쪽(원문을 보여 줌)을 택한다.
"""
from __future__ import annotations

import re
import unicodedata

# 긴 표기부터 찾는다(mg 안의 g, mL 안의 L을 따로 잡지 않도록).
_UNITS = [
    (r"마이크로그램|mcg|μg|ug", "μg"),
    (r"밀리그램|mg", "mg"),
    (r"킬로그램|kg", "kg"),
    (r"밀리리터|ml", "mL"),
    (r"리터|l", "L"),
    (r"그램|g", "g"),
    (r"국제단위|iu", "IU"),
    (r"%|퍼센트", "%"),
]
_UNIT_ALT = "|".join(f"(?:{p})" for p, _ in _UNITS)
_NUM = r"\d+(?:[.,]\d+)?"
_PAIR_RE = re.compile(rf"({_NUM})(?:\s*[~～\-–]\s*({_NUM}))?\s*({_UNIT_ALT})(?![a-z])", re.I)
_BARE_UNIT_RE = re.compile(rf"(?<![a-z])({_UNIT_ALT})(?![a-z])", re.I)


def _norm(s: str) -> str:
    return unicodedata.normalize("NFKC", s or "").replace("µ", "μ")


def _unit(tok: str) -> str:
    t = tok.lower()
    for p, u in _UNITS:
        if re.fullmatch(p, t, re.I):
            return u
    return t


def _num(n: str) -> str:
    n = n.replace(",", "")
    return n.rstrip("0").rstrip(".") if "." in n else n


def unit_pairs(text: str) -> set[tuple[str, str]]:
    pairs = set()
    for a, b, u in _PAIR_RE.findall(_norm(text)):
        unit = _unit(u)
        pairs.add((_num(a), unit))
        if b:
            pairs.add((_num(b), unit))
    return pairs


def unit_mismatch(out: str, src: str) -> list[str]:
    """원문과 다른 '숫자+단위', 원문에 없는 단위를 돌려준다. 비어 있으면 통과."""
    src_pairs = unit_pairs(src)
    bad = [f"{n}{u}" for n, u in sorted(unit_pairs(out) - src_pairs)]
    # 한글 단위(밀리그램 등)만 검사한다. 영문 한 글자(g, l)는 단어 속 글자와 헷갈려 숫자 없이 따로 보지 않는다.
    src_units = {u for _, u in src_pairs} | {_unit(m) for m in _BARE_UNIT_RE.findall(_norm(src)) if len(m) > 2}
    for m in _BARE_UNIT_RE.findall(_norm(out)):
        if len(m) > 2 and re.search(r"[가-힣]", m) and _unit(m) not in src_units:
            bad.append(_unit(m))
    return sorted(set(bad))
