"""평가용 별도 표본 800건(12/29)의 정답을 만든다. 사람과 서류는 모두 가상이다.
- 일반 500건: 서류 읽기와 약 연결을 잰다(처방전 250, 약봉투 250).
- 중증 300건: 항암제·먹는 면역억제제 하나씩. 허가 효능에 병명이 있음(IN) 100, 없음(OUT) 100, 병명이 적힌 서류가 없음(NODX, 약봉투) 100.
  정답은 아래 병명 표(TARGET)와 식약처 허가 효능 글로만 정한다. 서비스 코드는 쓰지 않는다. OUT은 그 병을 뜻하는 낱말도, '고형암'처럼 넓은 말도 효능에 없는 약만 쓴다.
약은 식약처 허가 품목 가운데 개발용·앞선 시험에 쓰지 않은 품목에서 무작위로 고른다(씨앗 20261229). 서비스 코드는 쓰지 않는다.
잠가 둔 시험 묶음(v2_test)은 열지 않고, 품목 목록만 manifest에서 읽어 겹치지 않게 한다."""
import hashlib
import json
import random
import re
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PILOT = "--pilot" in sys.argv  # 도구 점검용 12건. 진짜 표본과 씨앗이 다르다
WORK = ROOT / ("data/sample800_1229_pilot2" if PILOT else "data/sample800_1229")
sys.path[:0] = [str(ROOT / "scripts")]
from data_guard import known_item_seqs  # noqa: E402
from make_demo_persona import font  # noqa: E402

N, SEED = (12, 777) if PILOT else (800, 20261229)
BAD = re.compile(r"수출|외용|겔|크림|연고|점안|점이|질정|질캡슐|주사|백신|키트|좌제|패취|패치|흡입|스프레이|가글|치약")
LIQ, POW = re.compile(r"시럽|현탁액|내복액|액$|액\("), re.compile(r"과립|산$|산\(|세립|분말")
SUR = "강구남노단류문변서소신심안양엄여우원위유임전정조주지진차채천하한허현홍황"
G1, G2 = "가나다라마보서세소수시아연예유은이재정주지진채태하해현혜호희", "겸경규나람랑린민별빈솔숲슬영온우원윤율은찬표한현훈"
SEVERE_INGR = re.compile(r"티닙|시클립|파립|라시브|엔잘루타|비칼루타|아팔루타|다로루타|아비라테론|이도마이드|에베로리무스|타목시펜|카페시타빈|레트로졸|아나스트로졸|엑스메스탄|테가푸르|히드록시우레아|베네토클락스|익사조밉|소라페닙|파조파닙|"
                         r"라페닙|메티닙|이보시데닙|벨주티판|부설판|클로람부실|테모졸로미드|메게스트롤|카피바설팁|알펠리십|이나볼리십|트리플루리딘|미코페놀|타크로리무스|시클로스포린|사이클로스포린|아자티오프린|레플루노미드|시롤리무스")
# 병: (분류기호, 허가 효능에서 찾는 말, 그 병을 넓게 뜻하는 말)
TARGET = {
    "암": [("C34.9", r"폐암", r"폐암|폐의|폐선암|폐샘암"), ("C50.9", r"유방암", r"유방"), ("C61", r"전립[선샘]암", r"전립"), ("C64", r"신장암|신세포암", r"신장암|신세포|신암|콩팥"),
          ("C22.0", r"간세포암|간암", r"간암|간세포"), ("C73", r"갑상[선샘]암", r"갑상"), ("C16.9", r"위암", r"위암|위선암|위샘암|위장|위식도"), ("C18.9", r"결장암|직결장암|대장암", r"결장|직장|대장"),
          ("C25.9", r"췌장암", r"췌장|이자"), ("C56", r"난소암", r"난소|나팔관|복막"), ("C92.1", r"만성\s?골수성\s?백혈병", r"백혈병|필라델피아"), ("C90.0", r"다발[성]?\s?골수종", r"골수종"),
          ("C43.9", r"흑색종", r"흑색종"), ("C91.1", r"만성\s?림프구성\s?백혈병", r"백혈병|림프"), ("C92.0", r"급성\s?골수성\s?백혈병", r"백혈병|골수"), ("C67.9", r"방광암", r"방광|요로")],
    "면역": [("M06.9", r"류마티스\s?관절염|류마티스관절염", r"류마|류머|관절"), ("L40.9", r"건선", r"건선"), ("K50.9", r"크론", r"크론|장질환"), ("K51.9", r"궤양성\s?대장염|궤양대장염", r"대장염|장질환"),
            ("L20.9", r"아토피", r"아토피|습진"), ("Z94.0", r"신장?\s?이식|신장,[^.]{0,12}이식", r"이식"), ("M32.9", r"루푸스", r"루푸스|낭창")],
}
WIDE = re.compile(r"고형|악성\s?종양|신생물|각종\s?암|자가\s?면역|여러 가지 암")
CLINIC = ["(가상)가람내과의원", "(가상)노을종합병원", "(가상)다솜의원", "(가상)별빛대학교병원", "(가상)새길정형외과의원"]
PHARM = ["(가상)아침약국", "(가상)들꽃약국", "(가상)참약국", "(가상)누리약국"]
DAYS, HOW = [3, 5, 7, 14, 28, 30, 60, 90], ["식후 30분", "아침 식후", "저녁 식후", "취침 전"]


def fit(name):
    """처방전 약 이름 칸(470px)에 들어가는 이름. 괄호를 빼도 넘치면 쓰지 않는다."""
    for n in (name, name.split("(")[0].strip()):
        if n and font(30).getlength(n) <= 470:
            return n
    return None


def main():
    out = WORK / "cases.json"
    if (WORK / "frozen_before_run.txt").exists():
        raise SystemExit("이미 고정했어요. 표본을 다시 만들지 않습니다.")
    WORK.mkdir(parents=True, exist_ok=True)
    used = set(known_item_seqs())
    for f in ROOT.glob("data/persona_test_122*/cases.json"):
        for c in json.loads(f.read_text(encoding="utf-8")):
            used |= {t.get("truth_item_seq") for t in c.get("truth") or []}
    prods = [json.loads(x) for x in open(ROOT / "data/persona_test_1225/oral_index.jsonl", encoding="utf-8")]
    pool, sev, long_ = [], [], 0
    for seq, name, kind_, ingr, ee in prods:
        name = re.sub(r"\s+", "", name)
        if seq in used or BAD.search(name) or not ingr:
            continue
        p = fit(name)
        if not p:
            long_ += 1
            continue
        if SEVERE_INGR.search(ingr):
            if "전문" in kind_ and ("정" in name or "캡슐" in name):
                sev.append((seq, name, p, ingr, ee))
            continue  # 일반 표본에는 넣지 않는다
        pool.append((seq, name, p, ingr))
    kcd = json.loads((ROOT / "data/persona_test_1226/kcd.json").read_text(encoding="utf-8"))
    codes = sorted(k for k, v in kcd.items() if len(k) == 4 and k[0] in "ABCDEFGHIJKLMN" and v[2] != "N")
    rng = random.Random(SEED)
    pool.sort()
    rng.shuffle(pool)
    it, cases = iter(pool), []
    n_sev = N * 3 // 8
    plan = [None] * (N - n_sev) + ["IN", "OUT", "NODX"] * (n_sev // 3) + [None] * (n_sev % 3)
    sev.sort()
    cand = {"IN": [], "OUT": [], "NODX": [(s, None, None) for s in sev]}
    for s in sev:
        grp = "암" if re.search(r"암|백혈병|골수종|흑색종|림프종|종양", s[4]) else "면역"
        for code, hit, wide in TARGET[grp]:
            if re.search(hit, s[4]):
                cand["IN"].append((s, code, re.search(hit, s[4]).group()))
            elif not re.search(wide, s[4]) and not WIDE.search(s[4]) and len(s[4]) > 20:
                cand["OUT"].append((s, code, None))
    use = {}
    for k in cand:
        rng.shuffle(cand[k])

    def take(k):
        """같은 품목은 전체에서 세 번까지, 같은 성분과 병의 짝은 갈래마다 세 번까지만 쓴다."""
        for x in cand[k]:
            a, b = x[0][0], (k, re.sub(r"\[M\d+\]", "", x[0][3])[:5], x[1])
            if use.get(a, 0) < 3 and use.get(b, 0) < 3 and x not in done:
                use[a], use[b] = use.get(a, 0) + 1, use.get(b, 0) + 1
                done.append(x)
                return x
        raise SystemExit(f"중증 표본이 모자라요: {k}")
    done = []
    for i, sv in enumerate(plan, 1):
        kind = ("bag" if sv == "NODX" else "rx") if sv else ("rx" if i % 2 else "bag")
        y, m, d = rng.randint(1936, 2010), rng.randint(1, 12), rng.randint(1, 28)
        sex = rng.choice("MF")
        drugs = []
        pick = take(sv) if sv else None
        if sv and pick[1] in ("C50.9", "C56", "C61"):
            sex = "M" if pick[1] == "C61" else "F"
        for _ in range(1 if sv else rng.choices([1, 2, 3, 4], [20, 35, 30, 15])[0]):
            seq, name, printed, ingr = pick[0][:4] if sv else next(it)
            if LIQ.search(name):
                dose, unit = rng.choice([5, 10, 15]), "mL"
            elif POW.search(name) and "정" not in name and "캡슐" not in name:
                dose, unit = 1, "포"
            elif "캡슐" in name:
                dose, unit = rng.choice([1, 1, 1, 2]), "캡슐"
            else:
                dose, unit = rng.choice([1, 1, 1, 1, 1, 1, 2, 2, 0.5]), "정"
            drugs.append({"seq": seq, "name": name, "printed": printed, "ingr": ingr, "dose": dose, "unit": unit,
                          "times": rng.choice([1, 2, 3]), "days": rng.choice(DAYS), "how": rng.choice(HOW)})
        dx = [k[:3] + "." + k[3:] for k in rng.sample(codes, rng.choice([1, 1, 2]))] if kind == "rx" else []
        if sv:
            dx = [pick[1]] if pick[1] else []
        cases.append({"id": f"K{i:03d}", "kind": kind, "name": rng.choice(SUR) + rng.choice(G1) + rng.choice(G2), "birth": f"{y}-{m:02d}-{d:02d}", "sex": sex,
                      "date": f"2026-12-{rng.randint(1, 28):02d}", "clinic": rng.choice(CLINIC), "pharm": rng.choice(PHARM), "dx": dx, "drugs": drugs, "severe": sv, "efficacy": pick[0][4][:600] if sv else None})
    text = json.dumps(cases, ensure_ascii=False, indent=0)
    out.write_text(text, encoding="utf-8")
    print(f"표본 {len(cases)}건(처방전 {sum(c['kind'] == 'rx' for c in cases)}, 약봉투 {sum(c['kind'] == 'bag' for c in cases)}), 약 {sum(len(c['drugs']) for c in cases)}개",
          f"| 후보 {len(pool)}개, 이미 쓴 품목 {len(used)}개 제외, 이름이 칸보다 길어 뺀 품목 {long_}개 | 중증 {dict(Counter(c["severe"] for c in cases if c["severe"]))}, 품목 {len({c["drugs"][0]["seq"] for c in cases if c["severe"]})}종 | 정답 확인값 {hashlib.sha256(text.encode()).hexdigest()[:16]}")


if __name__ == "__main__":
    main()
