"""허가 문서('사용상의 주의사항')에 적힌 함께 쓰면 안 되는 약을 이번 처방 안에서 찾는다(2026-12-25).

식약처 DUR 병용금기 자료에 없어도 허가 문서에는 금기로 적힌 조합이 있다(예: 마비렛과 리팜피신).
- '투여하지 말 것'·'경고' 항목과, '병용하지 않는다·병용 금기'라고 잘라 말한 상호작용 문장만 본다.
- 다른 약의 성분 이름이 그 문장에 그대로 있을 때만 알린다. 약 계열 이름(예: MAO 저해제)만 적힌 경우는 찾지 못한다.
- '아스피린에 과민한 환자'처럼 알레르기·병력을 말하는 문장은 함께 쓰는 약의 금기가 아니므로 뺀다.
- 특정 환자나 용량에만 해당하는 문장은 cond=True로 알린다. 원문은 고치지 않는다.
"""
from __future__ import annotations

import html
import re
import xml.etree.ElementTree as ET
from functools import lru_cache

SQL = "SELECT item_seq::text AS item_seq, main_item_ingr, nb_doc_data AS nb FROM medicine_permit_detail WHERE item_seq::text = ANY($1::text[])"
SQL_DUR = "SELECT * FROM fn_dur_pairs_for_items($1::text[])"
_BAN_TITLE = re.compile(r"하지말것|하지마십시오|금기|투여금지")
_ALERT_TITLE = re.compile(r"^[^가-힣A-Za-z]*경고(?!항)")
_INTER_TITLE = re.compile(r"상호작용|병용|의약을복용하지말")
_CO = re.compile(r"병용|함께|동시|투여\s*중|복용\s*중|투여\s*받고|복용하고\s*있|투여하고\s*있|사용\s*중|치료를?\s*받고|치료\s*중|투여받는|복용하는")
_NO = re.compile(r"병용\s*(?:투여)?\s*(?:은|는|을|를)?\s*(?:금기|금지|하지\s*않|하지\s*말|해서는\s*안|하여서는\s*안|하면\s*안)|(?:함께|동시에)\s*(?:투여|복용|사용)\s*(?:하지\s*(?:않|말|마)|해서는\s*안|하여서는\s*안|하면\s*안)|병용\s*금기")
_ALLERGY = re.compile(r"과민|알레르기|알러지|천식|두드러기|병력|과거력|유발된|발진")
_COND = re.compile(r"(?:신장애|간장애|신부전|간부전|신기능|간기능|당뇨병|고령|소아|임부|가임)[^,.]{0,25}(?:환자|여성|경우|대하여|에서)|이상의?\s*용량|초과|mg\s*(?:이상|/일)|밀리그[램람]\s*이상|고용량|\d\s*회\s*이상|정맥\s*투여|정맥내|주사|바람직|[과와]\s*병용\s*(?:투여\s*)?시\s*[:：]|[과와]\s*병용하는\s*경우|가능하면|가급적|않는\s*등|병용\s*시\s*\)|부득이")
_SEP = re.compile(r"(?=(?:^|\s)(?:\d{1,2}\s*\)|\(\d{1,2}\)|[①-⑳]|[가-하]\s*[.)]\s))|(?<=다)\.\s+|(?<=것)\.?\s+(?=\d)")
_SALT = re.compile(r"(?:이|삼|반|일|사|오|세스키)?(?:수화물|염산염|황산염|수소염|말레산염|메실산염|베실산염|타르타르산염|주석산염|푸마르산염|숙신산염|시트르산염|인산염|아세트산염|브롬화물|브롬화수소산염|질산염|나트륨|칼륨|칼슘|마그네슘|트로메타민염?|베이스|미분화|과립|펠렛|고체분산체|제피과립).*$")
_FORM = re.compile(r"\s.*$|\(.*$|/.*$")
# 같은 성분을 다르게 적는 이름
ALIAS = [("리팜피신", "리팜핀"), ("카르바마제핀", "카바마제핀"), ("시클로스포린", "사이클로스포린"), ("클래리트로마이신", "클라리트로마이신", "클라리스로마이신"), ("페니토인", "디페닐히단토인"),
         ("에리트로마이신", "에리스로마이신"), ("히드로클로로티아지드", "하이드로클로로티아자이드"), ("와파린", "와르파린"), ("메토트렉세이트", "메토트렉사트"), ("발프로산", "디발프로엑스", "발프로에이트"),
         ("아세트아미노펜", "파라세타몰"), ("테오필린", "데오필린"), ("알로푸리놀", "알로퓨리놀"), ("시메티딘", "씨메티딘"), ("에르고타민", "에르고타민타르타르산염"), ("탄산리튬", "리튬"), ("티옥트산", "치옥트산"),
         ("프로프라놀롤", "프로프라노롤"), ("케토롤락", "케토롤락트로메타민"), ("플루복사민", "플루복사민말레산염"), ("이트라코나졸", "이트라코나졸"), ("니트로글리세린", "질산글리세린"), ("이소소르비드", "질산이소소르비드")]


def ingredient_names(main_item_ingr: str | None) -> list[str]:
    """'[M088]리팜피신|[M1]이소니아지드염산염' → ['리팜피신', '리팜핀', '이소니아지드']. 두 글자 이하는 다른 낱말과 섞여 쓰지 않는다."""
    out: list[str] = []
    for part in re.split(r"\|", main_item_ingr or ""):
        n = re.sub(r"\[M?\d+\]", "", part).strip()
        n = _FORM.sub("", n)
        base = _SALT.sub("", n) or n
        for x in (base,):
            if len(x) >= 3 or x in ("와파린", "리튬"):
                for group in ALIAS:
                    if x in group:
                        out += [g for g in group if g not in out]
                        break
                else:
                    if x not in out:
                        out.append(x)
    return out


def _text(el) -> str:
    raw = html.unescape("".join(el.itertext()))
    return re.sub(r"\s+", " ", re.sub(r"<[^>]*>", " ", raw)).strip()


_ONLY = re.compile(r"[(（][^()（）]*(?:병용\s*(?:투여)?\s*시|병용요법\s*시)[^()（）]*(?:한함|한한다|한해)[^()（）]*[)）]\.?")  # '(헬리코박터 박멸을 위해 클래리트로마이신과 병용시에 한함)'


def _near_ban(s: str, name: re.Pattern) -> bool:
    """상호작용 문장: 약 이름과 '병용하지 않는다'가 같은 구절에 있는지. '~하며, ~'로 끊기면 다른 약의 이야기다."""
    for m in name.finditer(s):
        for b in _NO.finditer(s):
            lo, hi = min(m.end(), b.end()), max(m.start(), b.start())
            gap = s[lo:hi] if hi > lo else ""
            if len(gap) <= 80 and not re.search(r"(?:으며|하며|되며|이며|지만|나,|고,)", gap):
                return True
    return False


def ban_sentences(nb_xml: str | None) -> list[tuple[str, bool]]:
    """함께 쓰면 안 된다고 적은 원문 조각들. (원문, 상호작용 항목인지)"""
    if not nb_xml:
        return []
    try:
        root = ET.fromstring(nb_xml)
    except ET.ParseError:
        return []
    out: list[tuple[str, bool]] = []
    seen: set[str] = set()
    for art in root.iter("ARTICLE"):
        title = re.sub(r"\s+", "", html.unescape(art.get("title") or ""))
        ban = bool(_BAN_TITLE.search(title)) and "의약을복용" not in title
        if not (ban or _ALERT_TITLE.search(title) or _INTER_TITLE.search(title)):
            continue
        for p in art.iter("PARAGRAPH"):
            for s in _SEP.split(_text(p)):
                s = (s or "").strip()
                # 상호작용 항목은 한 문단에 여러 약이 섞여 있어 문장마다 나누어 본다
                for t in ([s] if ban else re.split(r"(?<=[다음])(?=[\s.(])", s)):
                    t = t.strip(" .")
                    if len(t) < 6 or t in seen or not (_CO.search(t) if ban else _NO.search(t)):
                        continue
                    if not _ALLERGY.search(t) or _NO.search(t):
                        seen.add(t)
                        out.append((t, not ban))
    return out


@lru_cache(maxsize=2048)
def _name_re(name: str) -> re.Pattern:
    """띄어 쓴 이름도 찾고, 다른 이름의 뒷부분(아포모르핀의 '모르핀', 에스오메프라졸의 '오메프라졸')은 뺀다."""
    return re.compile(r"(?<![가-힣])" + r"\s*".join(map(re.escape, name)))


def _related(a: list[str], b: list[str]) -> bool:
    """같은 성분이거나 이름이 포함 관계인 성분(에스오메프라졸과 오메프라졸, 테노포비르의 두 형태)."""
    return any(x in y or y in x or x[:4] == y[:4] for x in a for y in b)


def find_pairs(rows: list[dict], known: set[frozenset] = frozenset()) -> list[dict]:
    """rows: [{item_seq, main_item_ingr, nb}]. known: DUR 자료로 이미 찾은 조합(다시 알리지 않는다)."""
    out: list[dict] = []
    names = {r["item_seq"]: ingredient_names(r.get("main_item_ingr")) for r in rows}
    for a in rows:
        sents = None
        for b in rows:
            key = frozenset((a["item_seq"], b["item_seq"]))
            if len(key) < 2 or key in known or not names[b["item_seq"]] or _related(names[a["item_seq"]], names[b["item_seq"]]):
                continue
            if sents is None:
                sents = ban_sentences(a.get("nb"))
            for s, inter in sents:
                body = _ONLY.sub("", s)
                if any((_near_ban(body, _name_re(n)) if inter else _name_re(n).search(body)) for n in names[b["item_seq"]]):
                    old = next((o for o in out if frozenset((o["item_seq_a"], o["item_seq_b"])) == key), None)
                    cond = bool(_COND.search(s))
                    if old is None:
                        out.append({"item_seq_a": a["item_seq"], "item_seq_b": b["item_seq"], "prohbt_content": s, "remark": None, "notification_date": None, "source": "PERMIT", "cond": cond})
                    elif old["cond"] and not cond:  # 조건 없이 금기인 문장을 앞세운다
                        old.update({"item_seq_a": a["item_seq"], "item_seq_b": b["item_seq"], "prohbt_content": s, "cond": False})
                    break
    return out


async def load_pairs(conn, seqs: list[str], with_cond: bool = False) -> list[dict]:
    """이번 처방의 병용 금기: 식약처 DUR 자료 + 허가 문서. 용량·환자 조건이 붙은 문장은 금기로 단정하지 않으므로 with_cond=True로 부른 곳에만 준다."""
    seqs = sorted({str(s) for s in seqs if s})
    if len(seqs) < 2:
        return []
    dur = [dict(r) for r in await conn.execute_query_dict(SQL_DUR, [seqs])]
    try:
        rows = await conn.execute_query_dict(SQL, [seqs])
        extra = find_pairs([dict(r) for r in rows], {frozenset((str(p["item_seq_a"]), str(p["item_seq_b"]))) for p in dur})
    except Exception:  # noqa: BLE001 - 허가 문서를 읽지 못해도 DUR 안내는 그대로 한다
        import logging
        logging.getLogger("uvicorn.error").exception("허가 문서 병용 금기 찾기 실패")
        extra = []
    return dur + [p for p in extra if with_cond or not p["cond"]]
