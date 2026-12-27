"""확인용 새 100명(12/26, W001~W100)의 약 후보를 무작위로 뽑는다. 앞선 시험(12/22~12/25)에 쓴 성분은 뺀다.
성분마다 한 품목, 순서도 무작위(씨앗 20261226). 이 순서대로 허가 효능을 사람이 읽고 병명을 정한다. 서비스 코드는 쓰지 않는다."""
import json
import random
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "data/persona_test_1226"
BAD = re.compile(r"수출|외용|겔|크림|연고|점안|질정|질캡슐|시럽|구강붕해|주사|/|복합|듀오|플러스|,|^\S*[가-힣]주\d*(?:mg|밀리|\(|$)|백신|키트")
FORM = re.compile(r"\(.*$|(장용성?|제피|서방성?)?(과립|펠렛|펠릿|분산체|고체분산체|미분화|분말).*$")
SALT = re.compile(r"(이|삼|반|일|사|오|세스키)?(수화물|염산염|황산염|말레산염|메실산염|베실산염|타르타르산염|주석산염|푸마르산염|숙신산염|시트르산염|인산염|아세트산염|브롬화물|브롬화수소산염|질산염|나트륨|칼륨|칼슘|마그네슘).*$")


def base(m):
    n = FORM.sub("", re.sub(r"\[M\d+\]", "", m or "").split()[0] if m else "")
    return SALT.sub("", n) or n


def main():
    prods = [json.loads(x) for x in open(ROOT / "data/persona_test_1225/oral_index.jsonl", encoding="utf-8")]
    by = {p[0]: p for p in prods}
    used, codes = set(), set()
    for f in [f for f in ROOT.glob("data/persona_test_122[2-5]*/cases.json")]:
        for c in json.loads(f.read_text(encoding="utf-8")):
            codes |= {k[0] for k in c.get("dx") or []}
            for t in c.get("truth") or []:
                p = by.get(t.get("truth_item_seq"))
                if p:
                    used |= {base("[M1]" + x) for x in re.split(r"\[M\d+\]", p[3] or "") if x.strip(" |")}
    pool = {}
    for p in prods:
        if (p[3] or "").count("[M") == 1 and "전문" in p[2] and not BAD.search(p[1]) and len(p[4]) > 8:
            b = base(p[3])
            if not any(b[:4] == u[:4] for u in used if u):
                pool.setdefault(b, []).append(p)
    rng = random.Random(20261226)
    names = sorted(pool)
    rng.shuffle(names)
    rows = [{"n": i, "ingr": b, "item": rng.choice(sorted(pool[b]))} for i, b in enumerate(names, 1)]
    (OUT / "draw.json").write_text(json.dumps({"rows": rows, "used_codes": sorted(codes), "used_ingr": sorted(x for x in used if x)}, ensure_ascii=False, indent=0), encoding="utf-8")
    print("앞선 시험 성분", len(used), "병", len(codes), "| 남은 성분", len(rows))


if __name__ == "__main__":
    main()
