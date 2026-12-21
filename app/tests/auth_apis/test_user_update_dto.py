"""내 정보 고치기(12/21): 출생 연도는 만 14세 이상(연도 기준)만 받는다."""
from datetime import date

import pytest
from pydantic import ValidationError

from app.dtos.users import UserUpdateRequest


def test_birth_year_over_14_ok():
    y = date.today().year - 14
    assert UserUpdateRequest(birth_year=y).birth_year == y
    assert UserUpdateRequest(birth_year=1972, gender="M", name="백도윤").gender == "M"


def test_birth_year_under_14_rejected():
    with pytest.raises(ValidationError, match="만 14세 이상"):
        UserUpdateRequest(birth_year=date.today().year - 7)


def test_partial_update_keeps_others_empty():
    d = UserUpdateRequest(name="홍길동").model_dump(exclude_none=True)
    assert d == {"name": "홍길동"}
