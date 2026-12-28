"""SYS-005·DOC-003: OCR 원문 저장 전, Haiku 전송 전 식별정보 가림.

규칙 기반이라 놓칠 수 있으므로 find_residual_pii로 다시 검사하고, 남으면 저장·전송하지 않는다.
약 이름·용량·횟수·일수·상병코드·진단명·날짜는 남긴다.
"""
from __future__ import annotations

import re
from collections import Counter

# (분류, 이름표, 바꿀 글자). 한 줄에 이름표가 여럿이면 가장 앞의 것을 쓰고, 그 뒤 값을 통째로 가린다.
LABELS = [
    ("RRN", r"주민\s*등록\s*번호|주민번호", "[주민번호]"),
    ("BIZ_NO", r"사업자\s*등록\s*번호|사업자\s*번호", "[사업자번호]"),
    ("RECEIPT_NO",
     r"영수증\s*번호|신분\s*확인\s*번호|신분\s*확인|현금\s*승인\s*번호"
     r"|승인\s*번호|카드\s*번호|거래\s*번호",
     "[영수증번호]"),
    ("ISSUE_NO", r"교부\s*번호|처방전\s*번호|검증\s*코드", "[교부번호]"),
    ("PATIENT", r"환자\s*정보", "[환자정보]"),
    ("NAME", r"(?:환자\s*)?성\s*명|환자명|수진자", "[이름]"),
    ("BIRTH", r"생년\s*월일", "[생년월일]"),
    ("REG_NO",
     r"(?<!주민)(?<!주민\s)(?<!사업자)(?<!사업자\s)등록\s*번호"
     r"|병록\s*번호|차트\s*번호|요양기관\s*기호|면허\s*번호",
     "[등록번호]"),
    ("DOCTOR", r"처[가-힣]\s*의사|처방의(?!료|약)|의사\s*성명|담당의|주치의|진료의(?![가-힣])", "[의사]"),  # '처명의사'·'처빵의사'처럼 잘못 읽어도(12/16)
    ("PHARMACIST",
     r"(?:조제|관리|개설|대표|담당|근무|복약지도)\s*약사(?:\s*성명|명)?"
     r"|약사\s*성명|약사명|조제자|(?<![가-힣])약사(?![가-힣])",
     "[약사]"),
    ("PHONE", r"(?:전화(?:\s*번호)?|TEL|Tel|FAX|Fax|팩스)(?=[\s:：.)]*\(?\d)", "[전화]"),
    ("ADDRESS", r"약국\s*주소|(?<![가-힣])주\s*소(?![가-힣])|소재지", "[주소]"),
    ("ORG",
     r"의료기관\s*명칭|요양기관\s*명|병원명|병원\s*정보|의료기관\s*정보"
     r"|처방\s*의료기관|처방전\s*발행\s*기관|발행\s*기관|조제\s*약국|약국명"
     r"|(?<![가-힣])상\s*호(?!작용)"
     r"|(?<![가-힣])(?:병원|의원|의료기관|진료\s*기관)(?=\s*[:：])",  # '병원: 우리들'처럼 칸 이름이 짧을 때(12/16)
     "[의료기관]"),
]
LABEL_RES = [(cat, re.compile(pat), ph) for cat, pat, ph in LABELS]
SEP = re.compile(r"^[\s:：|/\-.]*")

# 모양으로 찾는 규칙. 순서가 중요하다(주민번호를 긴 숫자보다 먼저).
P = {
    "RRN": re.compile(r"\d{6}\s*-\s*[1-8][\d*Xx]{6}"),
    "PHONE": re.compile(r"(?<!\d)(?:0\d{1,2}[-.)\s]\s?\d{3,4}[-.\s]\d{4}|1[5-9]\d{2}-\d{4})(?!\d)"),
    "BIZ_NO": re.compile(r"(?<!\d)\d{3}-\d{2}-\d{5}(?!\d)"),
    "ISSUE_NO": re.compile(r"제\s*\d{1,6}\s*호"),
    "ADDRESS": re.compile(
        r"[가-힣]+(?:특별시|광역시|특별자치시|도|시)\s+[가-힣]+(?:시|군|구)\s+"
        r"[가-힣0-9]+(?:로|길|동|읍|면)(?:\s*\d+(?:-\d+)?)?"),
    "BARCODE": re.compile(r"(?:\|+\s*){3,}[\w-]*"),
    "LONG_NO": re.compile(r"(?<!\d)\d{12,}(?!\d)"),
    "ENG_ORG": re.compile(r"(?i)\b(?:[a-z&.'\-]+\s+){0,4}(?:pharmacy|hospital|clinic|medical\s+center)\b"),
    "ORG": re.compile(r"[가-힣A-Za-z0-9]*(?:한의원|병원|의원|치과|클리닉|보건소|의료원)(?![가-힣])"),
    # 12/16: '의원'이 붙지 않은 진료과 이름 의원(튼튼내과·밝은안과), 센터, 재단·대학 이름. 앞에 이름이 있을 때만(진료과 칸의 '내과'는 남긴다)
    "ORG_DEPT": re.compile(r"[가-힣A-Za-z0-9]+(?:정형외과|신경외과|흉부외과|성형외과|외과|내과|이비인후과|피부과|안과|산부인과|비뇨기과|비뇨의학과"
                           r"|소아청소년과|소아과|가정의학과|신경과|정신건강의학과|재활의학과|마취통증의학과|통증의학과)(?:의원)?(?![가-힣])"),
    "ORG_CENTER": re.compile(r"[가-힣A-Za-z0-9]+(?:메디컬센터|의료센터|암센터|검진센터|병원센터)(?![가-힣])|[가-힣]*세브란스"),
    "ORG_FOUND": re.compile(r"[가-힣A-Za-z0-9○]+(?:의료재단|의료법인|학교법인)"),
    "ORG_UNIV": re.compile(r"[가-힣A-Za-z0-9]+(?:대학교|대학)\s*(?=\[의료기관\])"),  # '가톨릭대학교 [의료기관]' -> '[의료기관]'
    "PHARMACY": re.compile(r"[가-힣A-Za-z0-9]+약국"),
    # 12/16 조정용 200명 시험: 진단서 '의사 서도윤 (면허번호…' 꼴에서 의사 이름이 남았다
    "DOCTOR_NAME": re.compile(r"(?<=의사)\s+(?!성명|면허|처방|선생|상담|상의|진료|확인|소견|지시|판단|약사)[가-힣]{2,4}(?![가-힣])"),
    "DOCTOR_TITLE": re.compile(r"(?<![가-힣])[가-힣]{1,4}\s?(?:원장|교수)(?:님)?(?![가-힣])"),
    "NAME": re.compile(r"(?<![가-힣])[가-힣]\*{1,2}[가-힣]?(?![가-힣])"),
}
PH = {
    "RRN": "[주민번호]", "PHONE": "[전화]", "BIZ_NO": "[사업자번호]", "ISSUE_NO": "[교부번호]",
    "ADDRESS": "[주소]", "BARCODE": "[바코드]", "LONG_NO": "[번호]", "ENG_ORG": "[기관영문명]",
    "ORG": "[의료기관]", "ORG_DEPT": "[의료기관]", "ORG_CENTER": "[의료기관]", "ORG_FOUND": "[의료기관]", "ORG_UNIV": "",
    "PHARMACY": "[약국]", "DOCTOR_TITLE": "[의사]", "DOCTOR_NAME": " [의사]", "NAME": "[이름]",
}


def _first_label(line: str):
    best = None
    for cat, rx, ph in LABEL_RES:
        m = rx.search(line)
        if m and (best is None or m.start() < best[0].start()):
            best = (m, cat, ph)
    return best


# 표 칸 이름만 있는 줄(값이 아님). 이름표 바로 다음 줄이 이런 칸 이름이면 값은 그다음 줄에 있다(12/16)
FIELD_HEADER = re.compile(r"^\s*(?:질병\s*분류\s*기호|의료\s*기관|주민\s*등록\s*번호|나이\s*/?\s*성별|성별\s*/?\s*나이|성별|나이"
                          r"|처방\s*의사|면허\s*번호|교부\s*번호|진료과|병명|부병명|진단일|교부일|조제일|연락처|등록번호)\s*$")


PERSON_CATS = {"NAME", "DOCTOR", "PHARMACIST"}
_NOT_NAME = re.compile(r"면허|번호|성명|의사|약사|환자|병원|의원|약국|기호|성별|나이|생년")


def _person_tokens(text: str) -> list[str]:
    """이름표 뒤 값에서 사람 이름으로 보이는 2~4글자 한글 낱말만 뽑는다."""
    return [t for t in re.findall(r"(?<![가-힣])[가-힣]{2,4}(?![가-힣])", text or "") if not _NOT_NAME.search(t)][:2]


def _name_re(name: str):
    chars = [c for c in (name or "") if not c.isspace()]
    return re.compile(r"\s?".join(map(re.escape, chars))) if len(chars) >= 2 else None


def mask_lines(lines: list[str], known_names: list[str] | None = None) -> tuple[list[str], dict]:
    """OCR 줄 목록을 가린다. 이름표만 있고 값이 다음 줄에 있으면(표 칸 분리) 다음 줄을 통째로 가린다.
    known_names: 로그인 회원 이름처럼 이미 아는 이름. 이름표를 잘못 읽어도(예: 성명→성행) 그 이름 글자를 찾아 가린다."""
    counts: Counter = Counter()
    out: list[str] = []
    pending = None
    seen_names: set[str] = set()  # 이름표로 찾은 사람 이름. 같은 서류의 다른 줄에 또 나오면 함께 가린다
    for line in lines:
        if pending and FIELD_HEADER.match(line):  # 칸 이름이 이어지면 값은 더 아래에 있다
            out.append(line)
            continue
        if pending and _first_label(line) is None:
            cat, ph = pending
            if cat in PERSON_CATS:
                seen_names.update(_person_tokens(line))
            out.append(ph)
            counts[cat] += 1
            pending = None
            continue
        pending = None
        hit = _first_label(line)
        if hit:
            m, cat, ph = hit
            if SEP.sub("", line[m.end():]):
                if cat in PERSON_CATS:
                    seen_names.update(_person_tokens(line[m.end():]))
                line = line[:m.end()] + " " + ph
                counts[cat] += 1
            else:
                pending = (cat, ph)
        for cat, rx in P.items():
            line, n = rx.subn(PH[cat], line)
            if n:
                counts[cat] += n
        out.append(line)
    for nm in seen_names:  # 이름표 옆에서 찾은 이름이 다른 줄(예: 서명란)에 또 있으면 가린다
        rx = re.compile(r"(?<![가-힣])" + re.escape(nm) + r"(?![가-힣])")
        for i, ln in enumerate(out):
            out[i], n = rx.subn("[이름]", ln)
            if n:
                counts["SEEN_NAME"] += n
    for nm in known_names or []:
        rx = _name_re(nm)
        if rx:
            for i, ln in enumerate(out):
                out[i], n = rx.subn("[이름]", ln)
                if n:
                    counts["KNOWN_NAME"] += n
    return mask_org_neighbors(out, dict(counts))


RESIDUAL = {
    "RRN": re.compile(r"\d{6}\s*-\s*[1-8]"),
    "PHONE": P["PHONE"],
    "BIZ_NO": P["BIZ_NO"],
    "LONG_NO": P["LONG_NO"],
    "ENG_ORG": P["ENG_ORG"],
    "ORG": re.compile(r"[가-힣]+(?:한의원|병원|의원|보건소|의료원)(?![가-힣])"),
    "PHARMACY": re.compile(r"[가-힣]+약국"),
    "NAME": P["NAME"],
}


def find_residual_pii(text: str) -> list[str]:
    """가린 뒤에도 남은 식별정보 분류 목록. 비어 있어야 저장·전송할 수 있다."""
    return sorted(cat for cat, rx in RESIDUAL.items() if rx.search(text))


def age_band(birth_year: int, this_year: int) -> str:
    """SYS-005: AI에는 나이 대신 나이대만 보낸다."""
    return f"{((this_year - birth_year) // 10) * 10}대"


# 장식 글꼴 약국 이름은 OCR이 깨진 글자로 읽어 모양 규칙에 안 걸린다(예: 이무문작영).
# 약국을 가리키는 줄 앞뒤의 짧은 글자 줄을 위치로 가린다.
# 12/25: '씨앤피정(카모스타트메실산염)'처럼 제형 뒤에 성분 괄호가 붙은 약 이름은 가리지 않는다(약봉투 3장에서 약 이름이 사라졌다). 병원 칸은 진단명과 붙어 있을 수 있어 기준에서 뺀다.
ANCHORS = ("[전화]", "[주소]", "[약사]", "[기관영문명]", "[사업자번호]", "[약국]")
KEEP = re.compile(r"\d|\[|mg|ml|정\s*$|(?:정|캡슐|캅셀|산|액|환|과립)\s*[(（]|캡슐|캅셀|시럽|현탁|과립|연고|크림|패치|복용|식후|식전|아침|점심|저녁|취침|공복"
                  r"|상병|진단|질병|병명|분류|증$|염$|압$")

ADDR_EXTRA = re.compile(r"아파트|빌딩|타워|프라자|플라자|상가|오피스텔|\d+\s*층|번\s*출구|바로\s*앞|맞은\s*편")


def mask_org_neighbors(lines: list[str], counts: dict, window: int = 2) -> tuple[list[str], dict]:
    anchors = {i for i, line in enumerate(lines) if any(a in line for a in ANCHORS)}
    out = list(lines)
    for i in sorted(anchors):
        for j in range(max(0, i - window), min(len(out), i + window + 1)):
            core = re.sub(r"[\s.,·()]", "", out[j])
            if j not in anchors and "[" not in out[j] and ADDR_EXTRA.search(out[j]):
                out[j] = "[주소]"
                counts["ADDRESS"] = counts.get("ADDRESS", 0) + 1
                continue
            if j in anchors or not 2 <= len(core) <= 20 or KEEP.search(out[j]):
                continue
            out[j] = "[약국정보]"
            counts["ORG_NEAR"] = counts.get("ORG_NEAR", 0) + 1
    return out, counts


# ───────── 같은 사람 서류인지 비교하는 지문(가리기 전에 만들고, 원본 값은 어디에도 저장하지 않는다) ─────────
_NAME_LABEL = re.compile(r"(?:환자\s*)?성\s*명|환자명|수진자")
_NAME_VAL = re.compile(r"^[\s:：|/]*([가-힣]{2,4})(?![가-힣*])")
_BIRTH_LABEL = re.compile(r"생년\s*월일")
_DATE_VAL = re.compile(r"(?<!\d)((?:19|20)\d{2})\s*[-./년]\s*(\d{1,2})\s*[-./월]\s*(\d{1,2})(?!\d)")
_RRN_VAL = re.compile(r"(?<!\d)(\d{2})(\d{2})(\d{2})\s*-\s*[1-8]")
_NAME_STOP = {"환자", "성명", "이름", "보험", "건강", "의사", "약사", "생년월일", "진단일", "병명", "상병코드", "의료기관", "담당의", "성별", "주소", "환자성명", "처방전", "진단서", "복약설명서", "진료기록", "조제약", "약국", "의원", "병원"}


def _hmac(secret: str, kind: str, value: str) -> str:
    import hashlib
    import hmac
    return hmac.new(secret.encode(), f"{kind}:{value}".encode(), hashlib.sha256).hexdigest()


_AGE_VAL = re.compile(r"(?:남|여)(?:자|성)?\s*[/·,(]\s*(?:만\s*)?(\d{1,3})\s*세|나이\s*[:：]?\s*(?:만\s*)?(\d{1,3})\s*세")


def _age_years(lines: list[str]) -> list[int]:
    """약봉투의 '(남/42세)'에서 가능한 출생 연도. 만 나이인지 세는 나이인지 몰라 앞뒤 한 해를 함께 본다. '12세 이상' 같은 용법 글은 성별·나이 칸이 아니어서 보지 않는다."""
    from datetime import date
    age = next((int(m.group(1) or m.group(2)) for ln in lines if (m := _AGE_VAL.search(ln))), None)
    if age is None or age > 120:
        return []
    this = date.today().year
    base = next((y for ln in lines for m in _DATE_VAL.finditer(ln) if 2016 <= (y := int(m.group(1))) <= this), this)
    return [base - age - 1, base - age, base - age + 1]


def identity_fp(lines: list[str], secret: str) -> dict:
    """서류 글자(가리기 전)에서 생년월일(YYMMDD)과 이름을 찾아 비밀키로 해시한 값만 돌려준다.
    {'b': 생년월일 해시 | None, 'n': 이름 해시 | None}. 못 찾으면 None(이름이 별표로 가려진 서류 등)."""
    birth = name = None
    for i, line in enumerate(lines):
        if birth is None:
            m = _RRN_VAL.search(line)
            if m:
                birth = m.group(1) + m.group(2) + m.group(3)
            elif _BIRTH_LABEL.search(line):
                # 글자 읽기 순서가 달라 값이 라벨 앞 줄에 올 수도 있다: 앞뒤 줄의 날짜 중 생년월일답게(연도 2015 이하) 보이는 것을 고른다
                tail = line[_BIRTH_LABEL.search(line).end():] + " " + (lines[i + 1] if i + 1 < len(lines) else "")
                cands = list(_DATE_VAL.finditer(tail)) + (list(_DATE_VAL.finditer(lines[i - 1])) if i > 0 else [])
                d = next((c for c in cands if int(c.group(1)) <= 2015), None) or (cands[0] if cands else None)
                if d:
                    birth = d.group(1)[2:] + d.group(2).zfill(2) + d.group(3).zfill(2)
        if name is None:
            m = _NAME_LABEL.search(line)
            if m:
                if "*" in line[m.end():]:
                    continue  # 이름이 별표로 가려진 서류는 앞뒤 줄에서 억지로 찾지 않는다
                opts = [line[m.end():]] + ([lines[i + 1]] if i + 1 < len(lines) else []) + ([lines[i - 1]] if i > 0 else [])
                for o in opts:  # 같은 줄 → 다음 줄 → 앞 줄(값이 라벨 앞에 읽힌 경우) 순서로 찾는다
                    v = _NAME_VAL.match(o)
                    if v and v.group(1) not in _NAME_STOP:
                        name = v.group(1)
                        break
    fp = {"b": _hmac(secret, "b", birth) if birth else None, "n": _hmac(secret, "n", name) if name else None,
          "y": _hmac(secret, "y", birth[:2]) if birth else None}  # y: 출생 연도 뒤 두 자리(회원 정보와 비교용)
    if not birth and (years := _age_years(lines)):  # 12/25: 생년월일 없이 나이만 있는 약봉투
        fp["a"] = [_hmac(secret, "y", f"{y % 100:02d}") for y in years]
    return fp


def birth_fp(fp: dict | None, yymmdd: str, secret: str) -> dict:
    """서류에 생년월일이 없을 때 PDF 비밀번호(생년월일)로 지문을 채운다. 서류에 적힌 생년월일이 있으면 그것을 쓴다."""
    fp = dict(fp or {"b": None, "n": None, "y": None})
    if not fp.get("b"):
        fp.pop("a", None)
        fp.update(b=_hmac(secret, "b", yymmdd), y=_hmac(secret, "y", yymmdd[:2]))
    return fp


def same_person(a: dict | None, b: dict | None) -> str:
    """SAME(생년월일·이름 모두 같음) / LIKELY(생년월일만 같고 이름 정보 없음) / DIFFERENT(생년월일이 다름) / UNKNOWN."""
    a, b = a or {}, b or {}
    if a.get("b") and b.get("b"):
        if a["b"] != b["b"]:
            return "DIFFERENT"
        if a.get("n") and b.get("n"):
            return "SAME" if a["n"] == b["n"] else "UNKNOWN"  # 이름만 다르면 글자 읽기 오류일 수 있어 사용자 확인으로 넘긴다
        return "LIKELY"
    return "UNKNOWN"


def member_fp(birth_year: int | None, name: str | None, secret: str) -> dict:
    """회원 정보(출생 연도·이름)로 서류 지문과 비교할 해시를 만든다."""
    return {"y": _hmac(secret, "y", f"{birth_year % 100:02d}") if birth_year else None,
            "n": _hmac(secret, "n", name.strip()) if name and name.strip() else None}


def member_match(me: dict | None, doc: dict | None) -> str:
    """회원 본인과 서류 비교. 출생 연도가 다르면 DIFFERENT, 연도가 같고 이름도 같으면 SAME, 이름을 못 읽었으면 LIKELY, 나머지는 UNKNOWN(본인 확인)."""
    me, doc = me or {}, doc or {}
    if me.get("y") and doc.get("y"):
        if me["y"] != doc["y"]:
            # 이름이 같은데 연도만 다르면 사진 글자 읽기 오류일 수 있어 '다른 사람'으로 막지 않고 본인 확인으로 넘긴다
            if me.get("n") and doc.get("n") and me["n"] == doc["n"]:
                return "UNKNOWN"
            return "DIFFERENT"
        if me.get("n") and doc.get("n"):
            return "SAME" if me["n"] == doc["n"] else "UNKNOWN"
        return "LIKELY"
    same_name = bool(me.get("n") and doc.get("n") and me["n"] == doc["n"])
    if me.get("y") and doc.get("a") and me["y"] not in doc["a"]:  # 나이가 회원 정보와 맞지 않는 약봉투: 이름까지 다르면 다른 사람
        return "DIFFERENT" if me.get("n") and doc.get("n") and not same_name else "UNKNOWN"
    return "LIKELY" if same_name else "UNKNOWN"


def name_differs(me: dict | None, doc: dict | None) -> bool:
    """서류에서 이름을 읽었고 회원 이름과 다른지(본인 확인 문구에 쓴다)."""
    me, doc = me or {}, doc or {}
    return bool(me.get("n") and doc.get("n") and me["n"] != doc["n"])


def differ_reason(me: dict | None, doc: dict | None) -> str | None:
    """본인 서류로 확인하지 못한 까닭(화면 안내용). 회원 정보와 맞으면 None.
    NAME: 이름이 다름 / BIRTH: 출생 연도(나이)가 다름 / BOTH: 둘 다 다름 / UNREAD: 이름이나 출생 연도를 읽지 못함."""
    me, doc = me or {}, doc or {}
    if member_match(me, doc) in ("SAME", "LIKELY"):
        return None
    year = bool(me.get("y") and ((doc.get("y") and me["y"] != doc["y"]) or (not doc.get("y") and doc.get("a") and me["y"] not in doc["a"])))
    name = name_differs(me, doc)
    return "BOTH" if year and name else "BIRTH" if year else "NAME" if name else "UNREAD"
