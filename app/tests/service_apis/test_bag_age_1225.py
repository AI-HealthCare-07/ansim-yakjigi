"""생년월일 없이 이름과 나이만 있는 약봉투의 본인 확인(12/25)."""
from app.services.pii_mask import identity_fp, member_fp, member_match, name_differs

K = "k"
BAG = identity_fp(["(가상)바른약국", "성명 임민준(남/42세)", "조제일 2026-12-24"], K)


def test_이름과_나이가_모두_다르면_다른_사람():
    assert member_match(member_fp(1962, "도하늘", K), BAG) == "DIFFERENT"


def test_본인_약봉투는_그대로_통과한다():
    assert member_match(member_fp(1984, "임민준", K), BAG) == "LIKELY"
    assert member_match(member_fp(1985, "임민준", K), BAG) == "LIKELY"  # 세는 나이로 적은 약봉투


def test_하나만_다르면_막지_않고_묻는다():
    assert member_match(member_fp(1970, "임민준", K), BAG) == "UNKNOWN"
    assert member_match(member_fp(1984, "김다른", K), BAG) == "UNKNOWN"
    assert name_differs(member_fp(1984, "김다른", K), BAG) and not name_differs(member_fp(1984, "임민준", K), BAG)


def test_용법의_나이는_환자_나이로_보지_않는다():
    fp = identity_fp(["성명 임민준", "만 12세 이상 1회 1정", "소아 6세 미만은 먹지 마세요"], K)
    assert "a" not in fp and member_match(member_fp(1962, "도하늘", K), fp) == "UNKNOWN"
