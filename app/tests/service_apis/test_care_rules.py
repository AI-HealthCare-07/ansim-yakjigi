"""12/21 가족·돌봄 등록: 권한 범위 규칙과 등록 입력 검사(DB 없이)."""
from datetime import date

import pytest

from app.services import care, care_scope
from app.services.care import CareError, LinkRequest, validate_link

TODAY = date(2026, 12, 21)
SIG = "M10 10 L20 20 L30 25 L40 30 Q50 40 60 45"
A = "/api/v1"


# ---------------------------------------------------------------- 권한 범위
@pytest.mark.parametrize("scope", ["FULL", "CARE_BASIC", "GUIDE_READ", "SCHEDULE_READ"])
@pytest.mark.parametrize("method,path", [
    ("POST", f"{A}/users/me/withdrawal"), ("DELETE", f"{A}/users/me/health-consent"),
    ("GET", f"{A}/care/links"), ("POST", f"{A}/auth/login")])
def test_never_on_behalf(scope, method, path):
    ok, reason = care_scope.allowed(scope, method, path)
    assert not ok and reason == "CARE_SELF_ONLY"


def test_full_can_manage_documents_and_chat():
    assert care_scope.allowed("FULL", "POST", f"{A}/documents")[0]
    assert care_scope.allowed("FULL", "POST", f"{A}/chat/sessions")[0]
    assert care_scope.allowed("FULL", "POST", f"{A}/documents/x/ai-consent")[0]


def test_care_basic_no_chat_no_ai():
    assert care_scope.allowed("CARE_BASIC", "POST", f"{A}/documents")[0]
    assert care_scope.allowed("CARE_BASIC", "PUT", f"{A}/documents/x/confirmation")[0]
    assert care_scope.allowed("CARE_BASIC", "POST", f"{A}/chat/sessions") == (False, "CARE_NO_CHAT")
    assert care_scope.allowed("CARE_BASIC", "POST", f"{A}/documents/x/ai-consent") == (False, "CARE_NO_AI")


def test_guide_read_only_get_guide_and_schedule():
    assert care_scope.allowed("GUIDE_READ", "GET", f"{A}/documents/x/guide")[0]
    assert care_scope.allowed("GUIDE_READ", "GET", f"{A}/documents/x/schedule")[0]
    assert care_scope.allowed("GUIDE_READ", "POST", f"{A}/documents/x/guide") == (False, "CARE_READ_ONLY")
    assert care_scope.allowed("GUIDE_READ", "GET", f"{A}/documents/x/same-rx/y") == (False, "CARE_OUT_OF_SCOPE")


def test_schedule_read_only_schedule():
    assert care_scope.allowed("SCHEDULE_READ", "GET", f"{A}/documents/x/schedule")[0]
    assert care_scope.allowed("SCHEDULE_READ", "GET", f"{A}/documents/x/guide") == (False, "CARE_OUT_OF_SCOPE")
    assert care_scope.allowed("SCHEDULE_READ", "GET", f"{A}/documents/member-info")[0]


def test_unknown_scope_denied():
    assert care_scope.allowed("ADMIN", "GET", f"{A}/documents/x/guide") == (False, "CARE_SCOPE_UNKNOWN")


def test_ai_only_full():
    assert care_scope.ai_allowed("FULL")
    assert not any(care_scope.ai_allowed(s) for s in ("CARE_BASIC", "GUIDE_READ", "SCHEDULE_READ"))


def test_action_labels():
    assert care_scope.action_label("POST", f"{A}/documents") == "서류 올리기"
    assert care_scope.action_label("GET", f"{A}/documents/x/guide") == "안내서 보기"
    assert care_scope.action_label("GET", f"{A}/documents/member-info") is None


# ---------------------------------------------------------------- 입력 검사
def _child(**kw):
    base = dict(link_type="CHILD", name="시험", relation="부모", birth_date=date(2019, 5, 1), gender="F",
                attest=True, phone_auth_demo=True)
    base.update(kw)
    return LinkRequest(**base)


def test_child_ok():
    v = validate_link(_child(), TODAY)
    assert v["scope"] == "FULL" and v["consent_by"] == "LEGAL_REP" and v["birth_year"] == 2019


@pytest.mark.parametrize("kw,code", [
    (dict(attest=False), "CARE_ATTEST"),
    (dict(phone_auth_demo=False), "CARE_AUTH"),
    (dict(birth_date=date(2012, 12, 21)), "CARE_CHILD_AGE"),   # 오늘 만 14세
    (dict(relation="이웃"), "CARE_RELATION"),
    (dict(birth_date=date(2027, 1, 1)), "CARE_BIRTH"),
])
def test_child_rejects(kw, code):
    with pytest.raises(CareError) as e:
        validate_link(_child(**kw), TODAY)
    assert e.value.code == code


def test_child_day_before_14_ok():
    assert validate_link(_child(birth_date=date(2012, 12, 22)), TODAY)["link_type"] == "CHILD"


def _ward(**kw):
    base = dict(link_type="WARD", name="시험", relation="성년후견인", birth_date=date(1940, 3, 3), gender="M",
                attest=True, phone_auth_demo=True, health_scope_attest=True)
    base.update(kw)
    return LinkRequest(**base)


def test_ward_ok_with_end_date():
    v = validate_link(_ward(guardianship_end=date(2028, 1, 1)), TODAY)
    assert v["consent_by"] == "GUARDIAN" and v["expires_at"].year == 2028


@pytest.mark.parametrize("kw,code", [
    (dict(health_scope_attest=False), "CARE_WARD_SCOPE"),
    (dict(birth_date=date(2010, 1, 1)), "CARE_WARD_AGE"),
    (dict(guardianship_end=date(2026, 12, 1)), "CARE_WARD_END"),
    (dict(relation="자녀"), "CARE_RELATION"),
])
def test_ward_rejects(kw, code):
    with pytest.raises(CareError) as e:
        validate_link(_ward(**kw), TODAY)
    assert e.value.code == code


def _assist(**kw):
    base = dict(link_type="ASSIST", name="시험", relation="자녀", birth_date=date(1945, 7, 7), gender="F",
                attest=True, signature_path=SIG)
    base.update(kw)
    return LinkRequest(**base)


def test_assist_ok_with_facility_and_notify():
    v = validate_link(_assist(landline_demo=True, facility_type="PHARMACY", facility_name="  행복약국 ",
                              facility_phone="02-123-4567", notify_phone="010-2222-3333"), TODAY)
    assert v["scope"] == "CARE_BASIC" and v["consent_by"] == "SELF"
    assert v["facility_name"] == "행복약국" and v["facility_phone"] == "021234567"
    assert v["notify_phone"] == "01022223333" and v["landline_check"] == "DEMO_CONFIRMED"
    assert (v["expires_at"].date() - TODAY).days == 182


@pytest.mark.parametrize("kw,code", [
    (dict(signature_path=None), "CARE_SIGNATURE"),
    (dict(signature_path="M1 1"), "CARE_SIGNATURE"),
    (dict(signature_path="<script>alert(1)</script>" * 3), "CARE_SIGNATURE"),
    (dict(birth_date=date(2015, 1, 1)), "CARE_ASSIST_AGE"),
    (dict(facility_name="행복약국"), "CARE_FACILITY"),
    (dict(facility_type="PHARMACY", facility_name="행복약국", facility_phone="12"), "CARE_FACILITY_PHONE"),
    (dict(notify_phone="02-123-4567"), "CARE_NOTIFY_PHONE"),
])
def test_assist_rejects(kw, code):
    with pytest.raises(CareError) as e:
        validate_link(_assist(**kw), TODAY)
    assert e.value.code == code


def test_share_type_not_created_directly():
    with pytest.raises(CareError) as e:
        validate_link(_assist(link_type="SHARE"), TODAY)
    assert e.value.code == "CARE_TYPE"


def test_turned_14_and_code():
    assert care.turned_14(2012, TODAY) and not care.turned_14(2013, TODAY)
    c = care.new_code()
    assert len(c) == 6 and c.isdigit() and care.hash_code(c) != care.hash_code("000000" if c != "000000" else "111111")


# 12/21 이분 정보 고치기
def test_subject_update_age_rules():
    from datetime import date as _d
    from app.services.care import CareError, validate_subject_update
    today = _d(2026, 12, 21)
    assert validate_subject_update("CHILD", _d(2019, 5, 8), "F", " 양서윤 ", today) == {"birth_year": 2019, "gender": "F", "name": "양서윤"}
    for t, b in (("CHILD", _d(2010, 1, 1)), ("WARD", _d(2010, 1, 1)), ("ASSIST", _d(2019, 1, 1))):
        try:
            validate_subject_update(t, b, "F", None, today)
            raise AssertionError(t)
        except CareError:
            pass
    try:
        validate_subject_update("SHARE", _d(1962, 12, 3), "M", None, today)
        raise AssertionError("share")
    except CareError as e:
        assert e.status == 403
    try:
        validate_subject_update("WARD", _d(2027, 1, 1), "F", None, today)
        raise AssertionError("future")
    except CareError as e:
        assert e.code == "CARE_BIRTH"


def test_name_required():
    from app.services.care import CareError, validate_subject_update
    try:
        validate_link(_child(name="  "))
        raise AssertionError("link")
    except CareError as e:
        assert e.code == "CARE_NAME"
    try:
        validate_subject_update("CHILD", date(2019, 5, 8), "F", None, date(2026, 12, 21))
        raise AssertionError("update")
    except CareError as e:
        assert e.code == "CARE_NAME"


def test_share_code_wrong_attempt_is_saved_outside_transaction():
    """12/22 가상 이용자 시험(P44)에서 발견: 틀린 번호를 넣으면 503이 나고 틀린 횟수가 저장되지 않았다.
    원인 ① 같은 SQL 값($2)을 SMALLINT 저장과 비교에 함께 써서 형식 오류, ② 거래 안에서 오류를 내 저장이 함께 취소됨."""
    import inspect

    from app.services import care

    src = inspect.getsource(care.accept_share_code)
    assert "CASE WHEN $2 >= $3" not in src
    assert "except _WrongCode:" in src
    after = src.split("except _WrongCode:", 1)[1]
    assert "UPDATE care_share_codes SET failed_attempts" in after  # 거래가 취소된 뒤 따로 저장
    assert care.CODE_MAX_FAILS == 5


def test_share_code_accept_twice_is_409_not_503():
    """12/23 가상 이용자 시험(Q44·Q46)에서 발견: 이미 연결된 가족이 번호를 다시 넣으면 고유 색인 위반으로 503이 났다."""
    import inspect

    from app.services import care

    src = inspect.getsource(care.accept_share_code)
    assert "CARE_EXISTS" in src
    assert src.index("CARE_EXISTS") < src.index("INSERT INTO care_links")  # 넣기 전에 확인
