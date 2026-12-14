"""RapidOCR 래퍼와 사진 품질 판단.

- 글자 찾기: 기본(v6 small), 글자 읽기: 한국어 v5 mobile (3.10 기본값은 한국어 미지원)
- 엔진은 처음 호출할 때 한 번만 만든다.
- 방향 판별(use_cls)은 기본으로 끈다(2026-11-30): 켜 두면 긴 줄(괄호·숫자 섞인 약 이름, 상병)을 거꾸로 뒤집어 읽어
  글자가 깨졌다(같은 이미지에서 끄면 0.92~1.00). 대신 평균 신뢰도가 기준 미만일 때만 켠 설정으로 한 번 더 읽어 나은 쪽을 쓴다
  (거꾸로 찍힌 사진 대비).
- 기준값은 임시값이다. 실제 처방전 사진으로 보정할 것.
"""
from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache

from rapidocr import LangRec, ModelType, OCRVersion, RapidOCR

MIN_AVG_SCORE = 0.80  # 평균 신뢰도가 이보다 낮으면 다시 찍기
MIN_CHARS = 20        # 읽힌 글자(공백 제외)가 이보다 적으면 다시 찍기


@dataclass
class OcrResult:
    lines: list[str]
    scores: list[float]

    @property
    def char_count(self) -> int:
        return sum(len(t.replace(" ", "")) for t in self.lines)

    @property
    def avg_score(self) -> float:
        return sum(self.scores) / len(self.scores) if self.scores else 0.0


@dataclass
class QualityVerdict:
    ok: bool
    reason: str | None  # None, "TOO_FEW_CHARS", "LOW_CONFIDENCE"
    avg_score: float
    char_count: int


@lru_cache(maxsize=2)
@lru_cache(maxsize=2)  # 모델을 호출마다 다시 불러오지 않는다(2026-12-01: 적용 누락을 고침)
def get_engine(use_cls: bool = False) -> RapidOCR:
    return RapidOCR(params={
        "Rec.lang_type": LangRec.KOREAN,
        "Rec.ocr_version": OCRVersion.PPOCRV5,
        "Rec.model_type": ModelType.MOBILE,
        "Global.use_cls": use_cls,
    })


def run_ocr(image) -> OcrResult:
    """image: 파일 경로, bytes, numpy 배열 또는 PIL 이미지."""
    def _read(use_cls: bool) -> OcrResult:
        r = get_engine(use_cls)(image)
        return OcrResult(lines=list(r.txts or []), scores=[float(s) for s in (r.scores or [])])

    res = _read(False)
    if res.avg_score < MIN_AVG_SCORE:  # 거꾸로 찍힌 사진일 수 있어 방향 판별을 켜고 한 번 더
        alt = _read(True)
        if alt.avg_score > res.avg_score:
            return alt
    return res


def judge_quality(res: OcrResult) -> QualityVerdict:
    avg, chars = round(res.avg_score, 3), res.char_count
    if chars < MIN_CHARS:
        return QualityVerdict(False, "TOO_FEW_CHARS", avg, chars)
    if avg < MIN_AVG_SCORE:
        return QualityVerdict(False, "LOW_CONFIDENCE", avg, chars)
    return QualityVerdict(True, None, avg, chars)


OCR_PDF_MAX_PAGES = 10   # 스캔 PDF는 앞쪽 이 쪽수까지만 읽는다
OCR_PDF_DPI = 170


def pdf_has_text_layer(raw: bytes, min_chars: int = 30) -> bool:
    """글자가 들어 있는 PDF인지(스캔한 그림 PDF는 False)."""
    import pymupdf
    with pymupdf.open(stream=raw, filetype="pdf") as d:
        return any(len(pg.get_text().strip()) >= min_chars for pg in list(d)[:OCR_PDF_MAX_PAGES])


def iter_ocr_inputs(path: str):
    """사진이면 경로 하나, PDF면 쪽마다 그림(numpy)으로 바꿔 차례로 내보낸다."""
    if not str(path).lower().endswith(".pdf"):
        yield path
        return
    import numpy as np
    import pymupdf
    with pymupdf.open(path) as d:
        for pg in list(d)[:OCR_PDF_MAX_PAGES]:
            pix = pg.get_pixmap(dpi=OCR_PDF_DPI, colorspace=pymupdf.csRGB, alpha=False)
            yield np.ascontiguousarray(np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.width, 3))


def run_ocr_file(path: str) -> OcrResult:
    """사진이든 PDF든 글자를 읽어 한 덩어리로 돌려준다."""
    lines: list[str] = []
    scores: list[float] = []
    for img in iter_ocr_inputs(path):
        r = run_ocr(img)
        lines += r.lines
        scores += r.scores
    return OcrResult(lines=lines, scores=scores)
