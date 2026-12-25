"""심평원·정부24·건강보험공단 진료내역 PDF에는 이름과 생년월일이 없다(12/25). 본인이 직접 확인하면 쓸 수 있게 한다."""
from glob import glob
from pathlib import Path

import pymupdf

from app.services import owner_gate as g
from app.services.pii_mask import identity_fp, member_fp, member_match

K = "k"
ME = member_fp(1984, "임정민", K)


def _fp(path):
    with pymupdf.open(path) as pdf:
        return identity_fp([ln for pg in pdf for ln in pg.get_text().splitlines()], K)


def test_public_history_pdfs_have_no_identity_and_need_self_confirmation():
    files = glob("app/tests/fixtures/hira_pdf/*.pdf")
    assert files
    for f in files:
        fp = _fp(f)
        v = g.pdf_verdict(member_match(ME, fp), "A_PDF_PARSE", fp)
        assert v == g.NO_ID, f
        assert g.after_answer("PENDING", v, True) == "CONFIRMED_SELF"
        assert g.after_answer("PENDING", v, False) == "BLOCKED"


def test_pdf_with_a_name_is_compared_as_before():
    other = identity_fp(["성명 김다른", "생년월일 1950-01-02"], K)
    assert g.pdf_verdict(member_match(ME, other), "A_PDF_PARSE", other) == "DIFFERENT"
    same_year = identity_fp(["성명 김다른"], K)
    assert g.after_answer("PENDING", g.pdf_verdict(member_match(ME, same_year), "A_PDF_PARSE", same_year), True) == "BLOCKED"


def test_unread_photo_is_still_blocked():
    assert g.pdf_verdict("UNKNOWN", "B_OCR", None) == "UNKNOWN"
    assert g.after_answer("PENDING", "UNKNOWN", True) == "BLOCKED"


def test_pdf_also_waits_for_confirmation_before_reading():
    src = Path("app/apis/v1/document_routers.py").read_text(encoding="utf-8")
    assert '!= "A_PDF_PARSE" and row.get("owner_check")' not in src


def _locked(pw):
    with pymupdf.open("app/tests/fixtures/hira_pdf/PB-0161.pdf") as d:
        return d.tobytes(encryption=pymupdf.PDF_ENCRYPT_AES_256, user_pw=pw, owner_pw=pw)


def test_locked_history_pdf_opens_with_birth_date_password():
    import pytest

    from app.services.documents import UploadError, password_birth, prepare_file
    raw = _locked("19841203")
    with pytest.raises(UploadError) as e:
        prepare_file(raw)
    assert e.value.code == "PDF_PASSWORD_REQUIRED"
    with pytest.raises(UploadError) as e:
        prepare_file(raw, "19991231")
    assert e.value.code == "PDF_PASSWORD_WRONG"
    f = prepare_file(raw, "1984-12-03")
    with pymupdf.open(stream=f.data, filetype="pdf") as d:
        assert not d.needs_pass
    assert password_birth("1984-12-03") == "841203" and password_birth("841203") == "841203"
    assert password_birth("hello") is None and password_birth("19849903") is None


def test_password_birth_date_checks_the_member():
    from app.services.pii_mask import birth_fp
    fp = birth_fp(None, "841203", K)
    assert member_match(ME, fp) == "LIKELY"
    assert member_match(member_fp(1952, "임정민", K), fp) == "DIFFERENT"  # 다른 사람의 진료내역
    named = identity_fp(["성명 김다른", "생년월일 1950-01-02"], K)
    assert birth_fp(named, "841203", K)["b"] == named["b"]
