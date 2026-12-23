"""12/23: 서버 컨테이너에 문장 찾기 모델이 없을 때 낱말 겹침으로 원문 문장을 찾는다(가상 이용자 시험 Q20·R22·R29)."""
from app.services import retrieval

P = [{"item_name": "A정", "text": "이 약을 복용하는 동안 음주를 피하십시오. 알코올은 간 손상 위험을 높일 수 있습니다."},
     {"item_name": "A정", "text": "임부 또는 임신하고 있을 가능성이 있는 여성에게는 투여하지 않는다."}]


def _no_model(*_a, **_k):
    raise ImportError("sentence_transformers 없음")


def test_model_missing_falls_back_to_keywords():
    hits = retrieval.rank("음주해도 괜찮나요?", P, embed=_no_model)
    assert hits and hits[0]["text"].startswith("이 약을 복용하는 동안 음주") and hits[0]["method"] == "KEYWORD"


def test_unrelated_question_finds_nothing():
    assert retrieval.rank("이 기록이 다른 사람에게 보이지는 않나요?", P, embed=_no_model) == []
