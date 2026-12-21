"""화면 용어 풀이 사전 만들기(12/21). 어려운 말·옛 표기는 지우지 않고 뒤에 (쉬운 말 또는 현재 공식 표기)를 붙인다.
출처: 식약처 「의약품 표시 등에 관한 규정」 별표1 쉬운 용어 786개, 식약처 식의약 용어 개선 55선, 서비스 보충 목록(현재 진료 표기).
결과는 app/static/review.html 의 /*GLOSS-START*/ ... /*GLOSS-END*/ 사이에 넣는다.
  python3 scripts/build_glossary.py
"""
import csv
import json
import re
from pathlib import Path

RAW = Path("data/raw")
HTML = Path("app/static/review.html")
# 두 글자 말은 다른 낱말 속에서 잘못 걸리기 쉬워(예: 건강의 '건', 구역질의 '구역') 약 문서에서 뜻이 분명한 것만 쓴다
SAFE2 = {"객담", "동통", "발적", "소양", "오심", "종창", "미란", "진전", "공복", "경추", "늑골", "농양", "기흉", "난청",
         "구취", "견통", "격통", "경직", "건염", "굴염", "게실", "내이", "냉한", "농포", "농흉", "누공", "요폐", "액취", "진양"}
# 별표1·55선에 없는 옛 표기 → 현재 진료·공식 표기
EXTRA = [("연소성 류마티양 관절염", "소아 류마티스 관절염"), ("류마티양 관절염", "류마티스 관절염"), ("류마티양관절염", "류마티스 관절염"),
         ("월경곤란증", "생리통"), ("원발월경통", "원발성 생리통"), ("퇴행성 관절질환", "퇴행성 관절염")]


def clean(term: str, easy: str) -> str:
    parts = [p.strip() for p in re.split(r"[,，]", easy) if p.strip() and p.strip() != term]
    return ", ".join(parts)


def build() -> dict:
    g: dict[str, str] = {}
    with (RAW / "easy_terms_mfds/쉬운용어_별표1_786개.csv").open(encoding="utf-8") as f:
        for r in csv.DictReader(f):
            hard, easy = r["현행 용어"], r["쉬운 용어"]
            hs, es = hard.split("/"), easy.split("/")
            for i, h in enumerate(hs):
                h, e = h.strip(), (es[i] if i < len(es) else es[-1]).strip()
                g.setdefault(h, e)
    with (RAW / "mfds_easy_terms_55/식의약_용어_개선_55선.csv").open(encoding="utf-8") as f:
        for r in csv.DictReader(f):
            g[r["개선 전 용어"].strip()] = r["개선 후 용어"].strip()  # 55선(최근 개선안)을 우선한다
    for h, e in EXTRA:
        g[h] = e
    out = {}
    for h, e in g.items():
        k = h.replace(" ", "")
        if not h or not e or re.search(r"[A-Za-z]", h):
            continue
        if len(k) < 2 or (len(k) == 2 and h not in SAFE2):
            continue
        e2 = clean(h, e)
        if e2 and e2 != h:
            out[h] = e2
    return dict(sorted(out.items()))


if __name__ == "__main__":
    gl = build()
    s = HTML.read_text(encoding="utf-8")
    js = "/*GLOSS-START*/const GLOSS=" + json.dumps(gl, ensure_ascii=False, separators=(",", ":")) + ";/*GLOSS-END*/"
    s, n = re.subn(r"/\*GLOSS-START\*/.*?/\*GLOSS-END\*/", lambda m: js, s, flags=re.S)
    assert n == 1, "review.html 에 GLOSS 자리 표시가 없어요"
    HTML.write_text(s, encoding="utf-8")
    print(len(gl), "개")
