"""본인 서류로 확인하지 못한 까닭을 화면에 알려 준다(12/25)."""
from pathlib import Path

from app.services.pii_mask import differ_reason, identity_fp, member_fp, member_match

K = "k"
RX = identity_fp(["환자 성명 임정민", "주민등록번호 841203-1******"], K)
BAG = identity_fp(["성명 임정민(남/42세)", "조제일 2026-12-24"], K)


def test_own_document_has_no_reason():
    me = member_fp(1984, "임정민", K)
    assert member_match(me, RX) == "SAME" and differ_reason(me, RX) is None
    assert member_match(me, BAG) == "LIKELY" and differ_reason(me, BAG) is None


def test_reason_tells_what_differs():
    for doc in (RX, BAG):
        assert differ_reason(member_fp(1952, "임정민", K), doc) == "BIRTH"
        assert differ_reason(member_fp(1984, "임민준", K), doc) == "NAME"
        assert differ_reason(member_fp(1952, "임민준", K), doc) == "BOTH"


def test_unread_document():
    assert differ_reason(member_fp(1984, "임정민", K), identity_fp(["환자 성명 임*민"], K)) == "UNREAD"
    assert differ_reason(member_fp(1984, "임정민", K), None) == "UNREAD"


def test_screen_explains_instead_of_asking_then_blocking():
    html = Path("app/static/review.html").read_text(encoding="utf-8")
    for w in ("서류의 나이나 출생 연도가 회원 정보와 달라요.", "서류에 적힌 이름이 회원 정보와 달라요.", "서류에서 이름이나 출생 연도를 읽지 못했어요."):
        assert w in html
    assert "약사에게 문의해 주세요.</div></div>`;\nlet NAME_DIFF" not in html


def test_emergency_notice_says_it_applies_to_every_drug():
    html = Path("app/static/review.html").read_text(encoding="utf-8")
    assert "모든 약에 공통되는 응급 안내" in html and "모든 약에 공통되는 안내입니다." in html
    assert "응급 상황이라면</b>" not in html


def test_banned_pair_is_not_read_or_listed_as_todays_dose():
    """금기로 확인된 약은 먹는 시간을 읽거나 '오늘 복용할 약'에 넣지 않고, 약사·병원 문의를 되풀이한다."""
    html = Path("app/static/review.html").read_text(encoding="utf-8")
    assert "먹는 시간을 읽어 드리지 않습니다" in html and "다시 한번 말씀드립니다." in html
    assert "드시기 전에 먼저 확인할 약" in html and "약사·병원에 물어볼 내용 보기" in html
    assert "임의로 끊지 말" not in html  # 금기 약을 계속 드시라는 말로 읽힐 수 있다
    assert html.count("이미 드셨다면") >= 2


def test_keep_taking_sentence_is_removed_only_when_a_banned_pair_exists():
    from app.services.approval_status import STOP
    from app.services.guide_builder import drop_keep_taking

    def g(pairs):
        return {"pairs": pairs, "approval_banner": "◆ 확인하세요. " + STOP, "off_label_note": "물어보세요. " + STOP,
                "approval_notes": [{"text": "가 " + STOP, "drugs": ["가정"]}, {"text": "다 " + STOP, "drugs": ["다정"]}]}
    a = drop_keep_taking(g([{"drug_a": "가정", "drug_b": "나정"}]))
    assert STOP not in a["approval_banner"] + a["off_label_note"] + a["approval_notes"][0]["text"]
    assert STOP in a["approval_notes"][1]["text"]
    assert drop_keep_taking(g([])) == g([])


def test_half_tablet_is_not_read_as_five():
    """음성: '0.5정'의 점에서 문장을 끊어 '다섯 알'로 읽던 문제(12/28). 음높이를 바꿔 소리가 떨리던 것도 되돌리지 않는다."""
    from pathlib import Path
    html = Path("app/static/review.html").read_text(encoding="utf-8")
    assert r"split(/(?<=[.!?。])(?!\d)\s*/)" in html and "[^.!?。]{1,170}" not in html
    assert ".pitch=" not in html
