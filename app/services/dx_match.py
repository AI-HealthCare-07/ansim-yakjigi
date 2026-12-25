"""서류에 적힌 병명이 약의 허가 효능·효과 문구(식약처) 안에 있는지 찾아 원문 그대로 돌려준다.

규칙: 병명에서 꾸밈말(본태성·급성 등)을 뺀 핵심어를 효능·효과 원문에서 찾는다. 찾으면 그 문장을 그대로 보여 주고,
못 찾으면 '근거를 찾지 못했어요'라고만 한다.
12/25: 병명은 질병분류기호별 표현 표(app/data/dx_terms.json)와 표기 통일(norm)로 넓게 찾는다. 새 가상 이용자 100명 시험에서
허가된 약인데도 공식 병명과 허가 문서의 표현이 달라 '찾지 못했다'고 안내한 사람이 35명이었다. 적합 여부·복용 권유·판단은 하지 않는다. 못 찾았다고 해서 맞지 않는다는 뜻도 아니다.
"""
from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path

_PAREN = re.compile(r"\([^)]*\)")
_MOD = re.compile(r"^(?:본태성|일차성|원발성|이차성|급성|만성|기타|상세불명의|상세불명|합병증을\s*동반하지\s*않은|합병증을\s*동반한|주요)\s*")
_SPLIT = re.compile(r"(?<=[.。])\s+|\n+|[•·ㆍ※]|\s*\d+\)\s*")
# 병명 핵심어 → 효능·효과 문구에서 함께 찾을 말(코드로 고정한 표)
SYNONYMS = {"당뇨병": ["당뇨"], "위궤양": ["위궤양", "궤양"], "십이지장궤양": ["십이지장궤양", "궤양"],
            "골관절염": ["골관절염", "관절염"], "우울에피소드": ["우울에피소드", "우울증", "우울장애"],
            # 12/17 시연에서 못 찾은 것: 공식 병명과 허가 문구의 표현 차이
            "고지질혈증": ["고지질혈증", "고지혈증", "이상지질혈증", "고콜레스테롤혈증"],
            "고지혈증": ["고지혈증", "고지질혈증", "이상지질혈증", "고콜레스테롤혈증"],
            "알레르기비염": ["알레르기비염", "알레르기성비염"], "알레르기성비염": ["알레르기성비염", "알레르기비염"],
            "비인두염": ["비인두염", "감기"],
            # 진단서의 구체적인 병명(12/17): 허가 문구는 '계절성 … 알레르기성 비염', '원발성 고콜레스테롤혈증'으로 적혀 있다
            "계절알레르기비염": ["계절알레르기비염", "계절성알레르기비염", "계절성및다년성알레르기성비염", "알레르기성비염"],
            "순수고콜레스테롤혈증": ["순수고콜레스테롤혈증", "고콜레스테롤혈증"],
            # 12/23 중증·희귀질환 시험(R 50명): 질병분류 공식 병명과 허가 효능 문구의 표현 차이
            "골수성백혈병": ["골수성백혈병", "만성골수성백혈병", "급성골수성백혈병"],
            "림프모구성백혈병": ["림프모구성백혈병", "급성림프모구성백혈병", "급성림프구성백혈병", "급성림프성백혈병"],
            "B-세포형만성림프구성백혈병": ["만성림프구성백혈병", "만성림프구백혈병", "소림프구성림프종"],
            "간세포암종": ["간세포암종", "간세포암", "간세포성암", "간암"],
            "기관지또는폐의악성신생물": ["폐암", "비소세포폐암", "소세포폐암", "기관지암"],
            "상엽,기관지또는폐의악성신생물": ["폐암", "비소세포폐암", "소세포폐암", "기관지암"],
            "신우를제외한신장의악성신생물": ["신세포암", "신장암", "신장세포암"],
            "뇌의악성신생물": ["뇌종양", "교모세포종", "신경교종", "성상세포종"],
            "결장의악성신생물": ["결장암", "대장암", "결장직장암"],
            "피부의악성흑색종": ["흑색종"],
            "갑상선의악성신생물": ["갑상선암", "갑상선수질암", "수질암", "갑상선분화암"],
            "골수섬유증": ["골수섬유증", "골수섬유화증"],
            "섬유증을동반한기타간질성폐질환": ["특발성폐섬유증", "폐섬유증", "간질성폐질환"],
            "특발성혈소판감소성자색반": ["면역성혈소판감소증", "혈소판감소성자반증", "특발성혈소판감소성자반증", "혈소판감소증"],
            "다발경화증": ["다발경화증", "다발성경화증"],
            "스핑고지질증": ["고셔병", "파브리병", "스핑고지질증"],
            "신장이식상태": ["신장이식", "동종신장", "신이식", "장기이식"],
            "거대세포바이러스병": ["거대세포바이러스", "CMV"],
            "폐결핵,객담현미경검사로세균학적으로확인된것": ["폐결핵", "다제내성결핵", "결핵"],
            "인체면역결핍바이러스병": ["HIV", "인체면역결핍바이러스"],
            "구리대사장애": ["윌슨병", "구리대사"],
            "고페닐알라닌혈증": ["고페닐알라닌혈증", "페닐케톤뇨증"],
            "담즙성경변증": ["원발성담즙성담관염", "담즙성담관염", "담즙성간경변"],
            "폐쇄성비대심근병증": ["비대성심근병증", "폐쇄성비대성심근병증", "비대심근병증"],
            "전신성뇌전증및뇌전증증후군": ["레녹스-가스토", "레녹스가스토"],
            "신경병성유전성가족성아밀로이드증": ["아밀로이드증", "트랜스티레틴아밀로이드"],
            "뇌하수체-의존성쿠싱병": ["쿠싱병", "쿠싱증후군"],
            "보통건선": ["건선", "판상건선"],
            # 12/24 허가 밖 처방 시험(T 100명): 표기만 다른 병명
            "다발골수종": ["다발골수종", "다발성골수종"], "비호지킨림프종": ["비호지킨림프종", "비호지킨성림프종"],
            "미만성대B-세포림프종": ["미만성거대B세포림프종", "미만성대B세포림프종", "광범위큰B세포림프종"],
            "2형당뇨병": ["2형당뇨", "제2형당뇨", "인슐린비의존성당뇨"], "만성콩팥병": ["만성콩팥병", "만성신장병", "만성신부전", "만성신질환"], "만성신장병": ["만성신장병", "만성콩팥병", "만성신부전", "만성신질환"],
            "콩팥병": ["만성콩팥병", "만성신장병", "만성신부전", "만성신질환"], "신장병": ["만성신장병", "만성콩팥병", "만성신부전", "만성신질환"],
            "발작성야간혈색소뇨": ["발작성야간혈색소뇨", "발작성야간헤모글로빈뇨"]}
_BRACKET = re.compile(r"\[([^\]]+)\]")  # '급성 비인두염[감기]'의 [감기]: 공식 병명에 붙은 쉬운 이름
_MALIG = re.compile(r"^(.+?)의?악성신생물")


_TERMS_FILE = Path(__file__).resolve().parents[1] / "data/dx_terms.json"
# '합병증이 없는 대상포진', '미만성 고이터를 동반한 갑상선독증', '무배란과 관련된 여성불임': 꾸미는 말 뒤의 병명
_LEAD = re.compile(r"^.*(?:없는|않는|않은|동반한|동반된|관련된|의한|인한|따른|있는)\s*(?=[가-힣])")
_MOD2 = re.compile(r"^(?:특발성|재발성|비기질성|순수|혼합성|전신성|신장\s*기원의|소아기|기타\s*명시된|명시된)\s*")
# 찾은 말이 다른 병명의 일부이면 그 병으로 보지 않는다: 폐동맥고혈압(고혈압 아님), 편두통(두통 아님), 하지불안(불안 아님)
_NOT_BEFORE = {"고혈압": "폐동맥|폐|문맥|안|두개내", "두통": "편", "불안": "하지", "위염": "주", "장염": "대|결", "결핵": "비", "부종": "황반|뇌|점막", "방광염": "간질", "말초신경병증": "당뇨병", "다발신경병증": "당뇨병", "말초신경장애": "당뇨병", "신경병증": "당뇨병", "우울장애": "", "통증": "", "동통": "",
               "당뇨병": "비", "호지킨림프종": "비"}
_ASCII = re.compile(r"[A-Za-z]")
_SAME = [(re.compile(r"간질(?!성|폐|방광|신)"), "뇌전증"), (re.compile(r"류마티(?:양|스양|스성|성)"), "류마티스"), (re.compile(r"샘(?=암|기능|비대|종|염|질환|중독|절제)"), "선"),
         (re.compile(r"콩팥"), "신장"), (re.compile(r"헌팅턴"), "헌팅톤"), (re.compile(r"알콜"), "알코올"), (re.compile(r"트리글리세리드"), "트리글리세라이드")]


def norm(text: str) -> str:
    """표기 차이를 없앤 비교용 글자. '강직성 척추염'과 '강직척추염', '손ㆍ발톱'과 '손발톱', '간질'과 '뇌전증'을 같게 본다. 화면에는 쓰지 않는다."""
    t = re.sub(r"[\s·ㆍ・‧\-‐–]+", "", text or "")
    t = re.sub(r"\((?:HIV|AIDS|[A-Za-z0-9,. ]+)\)", "", t)  # '만성골수성백혈병(CML)'처럼 가운데 낀 영문 약어
    for rx, to in _SAME:
        t = rx.sub(to, t)
    return re.sub(r"(?<=[가-힣])성(?=[가-힣])", "", t)


@lru_cache(maxsize=1)
def _code_terms() -> dict[str, list[str]]:
    try:
        return json.loads(_TERMS_FILE.read_text(encoding="utf-8"))["terms"]
    except (OSError, ValueError, KeyError):  # 표가 없으면 병명 글자만으로 찾는다
        return {}


def code_terms(code: str | None) -> list[str]:
    """질병분류기호로 찾을 말. 표에 있는 가장 자세한 코드의 말만 쓴다(간내 담관암 C22.1에 간암 C22의 말을 쓰지 않는다).
    당뇨병(E10~E14)은 합병증 코드에도 당뇨병 약을 쓰므로 앞 세 자리의 말을 함께 쓴다."""
    c = re.sub(r"[^A-Z0-9]", "", (code or "").upper())
    if not re.match(r"^[A-Z]\d{2}", c):
        return []
    c = c[:3] + ("." + c[3:] if len(c) > 3 else "")
    table, out = _code_terms(), []
    for k in [c[:n] for n in range(len(c), 2, -1)]:
        out += [t for t in table.get(k, []) if t not in out]
        if out and not re.match(r"^E1[0-4]", c):
            break
    return out


def _tail_terms(raw: str | None) -> list[str]:
    """꾸미는 말을 떼고 남은 병명."""
    n = _PAREN.sub("", _BRACKET.sub("", raw or "")).strip()
    out: list[str] = []
    cut = _LEAD.sub("", n).strip()
    for v in (cut, n):
        for _ in range(3):
            v = _MOD2.sub("", _MOD.sub("", v)).strip()
        v = re.sub(r"\s+", "", v)
        if len(v) >= 2 and v not in out:
            out.append(v)
    return out


def core_terms(dx: dict) -> list[str]:
    """병명(서류 글자·공식 병명)에서 꾸밈말을 빼고 찾을 말을 만든다."""
    out: list[str] = []
    for raw in (dx.get("name"), dx.get("kcd_name")):
        n = re.sub(r"^\((?:양방|한방)\)", "", raw or "")
        alias = [a.strip() for a in _BRACKET.findall(n) if len(a.strip()) >= 2]
        n = _PAREN.sub("", _BRACKET.sub("", n)).strip()
        for _ in range(3):
            n2 = _MOD.sub("", n).strip()
            if n2 == n:
                break
            n = n2
        n = re.sub(r"\s+", "", n)
        if n not in SYNONYMS and "," in n:  # '골수성백혈병,BCR/ABL-양성': 쉼표 뒤 세부 설명은 뺀다(12/23)
            n = n.split(",")[0]
        if len(n) >= 2:
            terms = list(SYNONYMS.get(n, [n]))
            m = _MALIG.match(n)  # '기관지 및 폐의 악성 신생물' → 효능 문구의 '폐암'·'기관지암'
            if m:
                terms += [o + "암" for o in re.split(r"및|또는|,|와|과", m.group(1)) if len(o) >= 1]
            for t in terms + [re.sub(r"\s+", "", a) for a in alias]:
                if t not in out:
                    out.append(t)
    extra = code_terms(dx.get("kcd_code"))
    for raw in (dx.get("name"), dx.get("kcd_name")):
        n = re.sub(r"\s+", "", _BRACKET.sub("", _PAREN.sub("", raw or "")))
        if _LEAD.match(raw or "") or _MOD2.match(_MOD.sub("", (raw or "").strip())):
            extra += [t for t in _tail_terms(raw) if t != n and not t.endswith("신생물")]
    return out + [t for t in dict.fromkeys(extra) if t not in out]


@lru_cache(maxsize=4096)
def _term_re(term: str) -> re.Pattern:
    t = norm(term)
    if _ASCII.match(t):  # CML·ALL 같은 영문 약어는 다른 낱말의 일부가 아닐 때만
        return re.compile(rf"(?<![A-Za-z]){re.escape(t)}(?![A-Za-z])", re.I)
    head = "".join(f"(?<!{x})" for x in _NOT_BEFORE.get(term, "").split("|") if x)
    if term.startswith("위"):  # 주위염(관절주위염·치주위염)은 위염이 아니다
        head += "(?<!주)"
    return re.compile(head + re.escape(t))


def _has_term(text: str, term: str) -> bool:
    """핵심어가 다른 병명의 일부(관절주위염의 '위염' 등)가 아니라 그 병명으로 들어 있는지 본다. text는 norm을 거친 글자."""
    return bool(term) and bool(_term_re(term).search(text))


def efficacy_sentences(ee: str | None, terms: list[str], limit: int = 3) -> list[str]:
    """효능·효과 원문에서 핵심어가 들어 있는 문장을 그대로 고른다."""
    if not ee or not terms:
        return []
    found: list[str] = []
    for s in _SPLIT.split(ee):
        s = (s or "").strip()
        if 2 <= len(s) <= 1500 and s not in found and any(_has_term(ns, t) for ns in (norm(s),) for t in terms):
            found.append(s)
        if len(found) >= limit:
            break
    return found
