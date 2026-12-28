"""서류가 본인 것인지에 대한 서버 판단. 화면이 아니라 서버가 최종으로 막는다."""
ALLOWED = {"CONFIRMED_AUTO", "CONFIRMED_SELF"}


def after_upload(verdict: str) -> str:
    """글자 읽기 직후 상태. 다른 사람으로 보이면 바로 막고, 이름·연도가 일치하면 자동 통과, 나머지는 본인 확인을 기다린다."""
    if verdict == "DIFFERENT":
        return "BLOCKED"
    return "PENDING"  # 이름·연도가 같아도 같은 이름의 다른 사람일 수 있어 본인 확인을 받는다


VERIFIED = {"SAME", "LIKELY"}  # 서류의 이름·생년월일이 회원 정보와 맞음(LIKELY는 생년월일만 맞고 이름을 읽지 못한 경우)


NO_ID = "NO_ID"  # 심평원·정부24·건강보험공단 진료내역 PDF처럼 이름과 생년월일이 적혀 있지 않은 서류(12/25)


def pdf_verdict(verdict: str, source_track: str | None, fp: dict | None) -> str:
    """표로 읽는 진료내역 PDF에 이름·생년월일·나이가 아예 없으면 NO_ID. 하나라도 있으면 다른 서류와 똑같이 비교한 결과를 쓴다."""
    if verdict == "UNKNOWN" and source_track == "A_PDF_PARSE" and not any((fp or {}).get(k) for k in ("b", "n", "y", "a")):
        return NO_ID
    return verdict


def after_answer(current: str, verdict: str, is_mine: bool) -> str:
    """'내 서류예요' 답변 후 상태. 이미 막힌 서류는 답변으로 풀 수 없다.
    본인 답변만으로는 통과시키지 않는다: 서류의 이름·생년월일이 회원 정보와 맞는다고 확인된 경우(SAME·LIKELY)에만 통과하고,
    다르거나(DIFFERENT) 읽지 못해 확인할 수 없으면(UNKNOWN) 막는다.
    이름이 원래 없는 진료내역 PDF(NO_ID)는 본인 확인을 마친 회원만 내려받을 수 있는 서류라, 본인이 직접 확인하면 통과한다."""
    if current == "BLOCKED" or not is_mine or verdict not in VERIFIED | {NO_ID}:
        return "BLOCKED"
    return "CONFIRMED_AUTO" if current == "CONFIRMED_AUTO" else "CONFIRMED_SELF"


def allowed(status: str) -> bool:
    return status in ALLOWED
