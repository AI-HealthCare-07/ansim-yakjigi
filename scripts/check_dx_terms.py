"""질병분류기호별 표현 표(app/data/dx_terms.json) 점검. 먹는 약의 허가 효능에 한 번도 나오지 않는 말과, 너무 많은 약에 걸리는 말을 찾는다.
실행: uv run python scripts/check_dx_terms.py (자료: data/persona_test_1225/oral_index.jsonl)"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from app.services.dx_match import _has_term, norm  # noqa: E402


def main():
    seen, texts = set(), []
    for line in open(ROOT / "data/persona_test_1225/oral_index.jsonl", encoding="utf-8"):
        x = json.loads(line)
        key = (x[3], x[4][:300])  # 같은 성분·같은 효능 글은 한 번만 본다
        if x[4].strip() and key not in seen:
            seen.add(key)
            texts.append((x[3] or x[1], norm(x[4])))
    blob = "\n".join(t for _, t in texts)
    table = json.loads((ROOT / "app/data/dx_terms.json").read_text(encoding="utf-8"))["terms"]
    none, broad = [], []
    for code, terms in table.items():
        hit = {t: _has_term(blob, t) for t in terms}
        if not any(hit.values()):
            none.append(f"{code}:{'|'.join(terms)}")
    for t in sorted({t for ts in table.values() for t in ts}):
        n = len({i for i, x in texts if _has_term(x, t)})
        if n >= 150:
            broad.append((n, t))
    print("효능 글", len(texts), "| 코드", len(table), "| 먹는 약에 없는 코드", len(none))
    print(" ".join(none))
    print("많이 걸리는 말", sorted(broad, reverse=True))


if __name__ == "__main__":
    main()
