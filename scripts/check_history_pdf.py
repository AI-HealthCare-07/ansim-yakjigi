"""진료내역 PDF가 왜 읽히지 않는지 표 모양만 확인한다. 이름·약·병명·날짜·병원은 출력하지 않는다.

실행: uv run python scripts/check_history_pdf.py "<PDF 경로>"   (비밀번호는 화면에 보이지 않게 입력받고 저장하지 않는다)
"""
import getpass
import re
import sys
from pathlib import Path

import pymupdf

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.services import pdf_table as t  # noqa: E402

# 머리글로 쓰이는 낱말만 그대로 보인다. 그 밖의 글자는 개수만 적는다.
KNOWN = re.compile(r"^(?:1[회일](?:투약량|투여량|투여횟수|투약횟수)|순번|번호|No\.?|구분|비고|입원|외래|합계|[가-힣·&/()\s]*(?:진료|조제|처방|투약|약품|의약품|성분|병.?의원|의료기관|약국|투여|횟수|일수|상병|병명|코드|용법|용량|기관|개시|시작|일자|형태|내원|본인부담|공단부담|총|금액|명칭|지도)[가-힣·&/()\s]*)$")


def head(cells):
    out = []
    for c in cells:
        s = re.sub(r"\s+", "", c or "")
        out.append(s if s and KNOWN.match(s) and not re.search(r"\d{2,}", s) and len(s) <= 14 else f"({len(s)}글자)")
    return out


def main():
    if len(sys.argv) < 2:
        sys.exit("PDF 경로를 함께 적어 주세요.")
    doc = pymupdf.open(sys.argv[1])
    locked = bool(doc.needs_pass)
    if locked and not doc.authenticate(re.sub(r"[\s.\-/]", "", getpass.getpass("PDF 비밀번호: "))):
        sys.exit("비밀번호가 맞지 않아요.")
    data = doc.tobytes(encryption=pymupdf.PDF_ENCRYPT_NONE)
    print("쪽 수", doc.page_count, "| 비밀번호", "있음" if locked else "없음")
    for i, page in enumerate(doc, 1):
        if i > 3:
            break
        tables = page.find_tables().tables
        chars = t._page_chars(page)
        print(f"[{i}쪽] 글자 {len(page.get_text().strip())}, 그림 {len(page.get_images())}, 방향 {page.rotation}, 표 글자 {len(chars)}, 표 {len(tables)}")
        for k, tb in enumerate(tables, 1):
            print(f"  표 {k}: {tb.row_count}줄 {tb.col_count}칸 | 첫 줄", head(t._grid_text(page, tb, chars)[0]))
    try:
        rx, dx = t.extract_records(data)
        print("약 줄", len(rx), "| 병명 줄", len(dx), "| 진료내역으로 알아봄", t.is_history(rx, dx))
        p = t.parse_prescription_pdf(data)
        rows = p["rows"] or p["visits"]
        print("날짜를 읽은 줄", sum(bool(re.match(r"\d{4}-\d{2}-\d{2}$", r.get("date") or "")) for r in rows), "| 병원을 읽은 줄", sum(bool(r.get("clinic")) for r in rows), "| 날수를 읽은 줄", sum(bool(r.get("total_days")) for r in p["rows"]))
    except t.UnsupportedPdf as e:
        print("표로 읽지 못함:", e)
    except Exception as e:  # noqa: BLE001
        print("오류:", type(e).__name__)


if __name__ == "__main__":
    main()
