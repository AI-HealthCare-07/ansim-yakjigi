"""쉬운 설명 생성 결과 채점(12/17). 정답 비교는 test만, 규칙 검사는 test·etc 모두.
규칙 검사(통과해야 미리 만든 설명으로 넣을 후보):
  1) 숫자: 결과에 나온 숫자가 모두 원문에 있다(용량·횟수를 지어내지 않음)
  1-1) 단위(12/18): 결과의 '숫자+단위'가 원문과 같다(㎍→mg 같은 단위 바꿈을 버림)
  2) 어려운 말: 식약처 쉬운 용어 786개·법제처 정비 대상 용어(3글자 이상)가 결과에 남은 수
  3) 형태: 비지 않음, 같은 구절 반복 없음, 원문 길이의 1.2배 이하
정답 비교(test): 글자 3-gram F1(정답 e약은요 대비). 기준선 = 원문을 그대로 냈을 때 점수.
  python3 scripts/score_easy_eval.py models/easy_lora_05b/eval
"""
import csv
import json
import re
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.services.unit_guard import unit_mismatch  # noqa: E402

NUM = re.compile(r"\d+(?:[.,]\d+)?")


def grams(t: str, n: int = 3) -> Counter:
    t = re.sub(r"\s+", "", t)
    return Counter(t[i:i + n] for i in range(max(0, len(t) - n + 1)))


def f1(a: str, b: str) -> float:
    x, y = grams(a), grams(b)
    hit = sum((x & y).values())
    if not hit:
        return 0.0
    p, r = hit / sum(x.values()), hit / sum(y.values())
    return 2 * p * r / (p + r)


def hard_terms() -> list[str]:
    raw = Path("data/raw")
    terms = set()
    with (raw / "easy_terms_mfds/쉬운용어_별표1_786개.csv").open(encoding="utf-8") as f:
        for r in csv.DictReader(f):
            terms.add((r.get("현행 용어") or "").strip())
    with (raw / "easy_law_terms/정비권고용어_순화어_5126개.csv").open(encoding="utf-8") as f:
        for r in csv.DictReader(f):
            terms.add((r.get("정비 대상 용어") or "").strip())
    return sorted((t for t in terms if len(t) >= 3 and re.search(r"[가-힣]", t)), key=len, reverse=True)


def unsupported(out: str, src: str) -> list[str]:
    """원문에 근거가 없는 문장: 문장의 글자 3-gram 중 원문에 있는 비율이 0.6 미만(16글자 이상 문장만)."""
    sg = set(grams(src))
    bad = []
    for sent in re.split(r"(?<=[.다요])\s+|\n", out):
        g = grams(sent)
        if sum(g.values()) >= 14 and sum(v for k, v in g.items() if k in sg) / sum(g.values()) < 0.6:
            bad.append(sent.strip()[:60])
    return bad


def check(p: dict, terms: list[str]) -> dict:
    out, src = p["output"], p["source"]
    srcnums = {n.replace(",", "") for n in NUM.findall(src)}
    newnums = sorted({n.replace(",", "") for n in NUM.findall(out)} - srcnums)
    hard = [t for t in terms if t in out]
    rep = bool(re.search(r"(.{12,}?)\1{2,}", out))
    unsup = unsupported(out, src)
    units = unit_mismatch(out, src)
    ok = bool(out) and not newnums and not units and not rep and not unsup and len(out) <= 1.2 * len(src) + 40
    return {"new_numbers": newnums, "unit_mismatch": units, "hard_left": hard[:5], "n_hard": len(hard), "repeat": rep,
            "unsupported": unsup, "form_ok": ok}


def main() -> None:
    d = Path(sys.argv[1] if len(sys.argv) > 1 else "models/easy_lora_05b/eval")
    terms = hard_terms()
    for name in ("test", "etc"):
        path = d / f"gen_{name}.jsonl"
        if not path.exists():
            continue
        rows = [json.loads(x) for x in path.open(encoding="utf-8")]
        res = []
        for p in rows:
            c = check(p, terms)
            c["src_hard"] = sum(1 for t in terms if t in p["source"])
            if p.get("target"):
                c["f1"], c["f1_copy"] = f1(p["output"], p["target"]), f1(p["source"], p["target"])
            res.append({**p, **c})
        (d / f"scored_{name}.jsonl").write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in res) + "\n", encoding="utf-8")
        print(f"== {name} ({len(res)}개)")
        for t in ("EE", "UD", "NB", None):
            sub = [r for r in res if t is None or r["task"] == t]
            if not sub:
                continue
            n = len(sub)
            line = (f"  {t or '전체'}: 검사 통과 {100 * sum(r['form_ok'] for r in sub) / n:.0f}% · "
                    f"새 숫자 {sum(bool(r['new_numbers']) for r in sub)}건 · 단위 불일치 {sum(bool(r['unit_mismatch']) for r in sub)}건 · 근거 없는 문장 {sum(bool(r['unsupported']) for r in sub)}건 · "
                    f"반복 {sum(r['repeat'] for r in sub)}건 · "
                    f"어려운 말 원문 {sum(r['src_hard'] for r in sub) / n:.1f} → 결과 {sum(r['n_hard'] for r in sub) / n:.1f}")
            if "f1" in sub[0]:
                line += f" · 정답 F1 {sum(r['f1'] for r in sub) / n:.3f} (원문 그대로 {sum(r['f1_copy'] for r in sub) / n:.3f})"
            print(line)


if __name__ == "__main__":
    main()
