"""질문과 뜻이 가까운 약 원문 문장 찾기(12/4 시연판 RAG). 문장 생성 없음, 원문 문장만 돌려준다.

- 대상: 올려 주신 약의 식약처 허가 문서(주의·이상반응·용법). DB에는 벡터를 저장하지 않고 질문할 때 잠깐 계산한다.
- 모델: intfloat/multilingual-e5-small (384차원). 질문은 'query: ', 문장은 'passage: ' 접두어.
- 점수가 기준(MIN_SCORE)에 못 미치면 '확인할 수 없어요'로 둔다(지어내지 않음). 기준은 시연 질문으로 맞춘다.
"""
from __future__ import annotations

import hashlib
import logging
import re

MODEL_NAME = "intfloat/multilingual-e5-small"
MIN_SCORE = 0.85  # 12/3 시연 약 3종으로 측정: 관련 질문 1등 0.84~0.89, 무관 0.79~0.87(가격·보험은 규칙으로 먼저 거절). scripts/calibrate_rag.py
MARGIN = 0.04     # 1등 점수에서 이 안에 드는 문장만 보여 준다
TOP_K = 3
MAX_PASSAGE_LEN = 500
TABLE_NOTE = "표로 된 내용은 여기에 옮기지 않았어요. 허가 원문이나 약사에게 확인해 주세요."  # guide_builder와 같은 안내 문구(검색 대상이 아니다)
MARKUP_RE = re.compile(r"</?[a-zA-Z][^>]*>|style\s*=")

log = logging.getLogger("uvicorn.error")
_model = None
_cache: dict[str, list] = {}


def _load():
    global _model
    if _model is None:
        from sentence_transformers import SentenceTransformer
        _model = SentenceTransformer(MODEL_NAME)
    return _model


def encode(texts: list[str], prefix: str):
    return _load().encode([prefix + t for t in texts], normalize_embeddings=True)


def build_passages(items: list[dict]) -> list[dict]:
    """items: chat_routers._load_items 결과. 주의 문장과 용법 문단 중 쓸 수 있는 것만."""
    out, seen = [], set()
    for it in items:
        texts = [("USAGE", p) for p in it.get("ud") or []] + [(w["warning_type"], w["sentence"]) for w in it.get("warnings") or []]
        for kind, t in texts:
            t = (t or "").strip()
            if not t or len(t) > MAX_PASSAGE_LEN or MARKUP_RE.search(t) or t == TABLE_NOTE or (it["item_name"], t) in seen:
                continue
            seen.add((it["item_name"], t))
            out.append({"item_name": it["item_name"], "kind": kind, "text": t})
    return out


# 12/23: 서버 컨테이너에는 문장 찾기 모델(sentence-transformers, ai 묶음)이 설치되어 있지 않다.
# 모델을 못 쓰면 낱말 겹침(두 글자 묶음)으로 가까운 원문 문장을 찾는다. 기준을 높게 잡아 관계없는 문장은 보이지 않는다.
KW_MIN = 0.5      # 질문의 내용 낱말 중 원문 문장에 들어 있는 비율의 하한
_STOP_W = {"이", "약", "약을", "약이", "약은", "이약", "먹어도", "먹는", "먹고", "먹으면", "복용", "복용해도", "되나요", "될까요",
           "괜찮나요", "괜찮을까요", "알려", "주세요", "있나요", "하나요", "인가요", "어떻게", "무엇", "뭐", "저는", "제가",
           "이거", "그냥", "혹시", "해도", "해", "다시", "설명", "궁금해요", "동안", "중", "때"}
_model_failed = False


def _content_stems(query: str) -> list[str]:
    """질문의 내용 낱말 앞 두 글자(조사·어미를 대신 떼는 간단한 방법). 흔한 말과 한 글자 낱말은 뺀다."""
    out = []
    for w in re.findall(r"[가-힣A-Za-z0-9]+", query):
        if w in _STOP_W or len(w) < 2 or w.isdigit():
            continue
        st = w[:2]
        if st not in out:
            out.append(st)
    return out


def keyword_rank(query: str, passages: list[dict], k: int = TOP_K) -> list[dict]:
    """모델 없이 쓰는 대체 찾기: 질문의 내용 낱말이 원문 문장에 얼마나 들어 있는지로 고른다."""
    stems = _content_stems(query)
    if not stems:
        return []
    scored = []
    for p in passages:
        text = re.sub(r"\s+", "", p["text"])
        hits = sum(1 for s in stems if s in text)
        ratio = hits / len(stems)
        if hits >= 1 and ratio >= KW_MIN:
            scored.append((ratio, hits, p))
    scored.sort(key=lambda x: (-x[0], -x[1]))
    return [dict(p, score=round(r, 4), method="KEYWORD") for r, _, p in scored[:k]]


def rank(query: str, passages: list[dict], embed=encode, k: int = TOP_K, min_score: float = MIN_SCORE) -> list[dict]:
    global _model_failed
    if not passages:
        return []
    if _model_failed and embed is encode:
        return keyword_rank(query, passages, k)
    try:
        return _embed_rank(query, passages, embed, k, min_score)
    except Exception:  # noqa: BLE001  모델이 없거나 불러오지 못함
        if embed is encode:
            _model_failed = True
        log.warning("문장 찾기 모델을 쓸 수 없어 낱말 겹침으로 찾아요")
        return keyword_rank(query, passages, k)


def _embed_rank(query: str, passages: list[dict], embed, k: int, min_score: float) -> list[dict]:
    key = hashlib.sha1("\n".join(p["item_name"] + p["text"] for p in passages).encode()).hexdigest()
    if key not in _cache:
        _cache[key] = embed([p["text"] for p in passages], "passage: ")
        if len(_cache) > 20:
            _cache.pop(next(iter(_cache)))
    q = embed([query], "query: ")[0]
    scores = _cache[key] @ q
    order = sorted(range(len(passages)), key=lambda i: -float(scores[i]))
    log.info("RAG '%s' 상위 점수: %s", query[:30], [(passages[i]['item_name'][:6], passages[i]['text'][:18], round(float(scores[i]), 3)) for i in order[:3]])
    top = float(scores[order[0]])
    floor = max(min_score, top - MARGIN)
    return [dict(passages[i], score=round(float(scores[i]), 4)) for i in order[:k] if float(scores[i]) >= floor]
