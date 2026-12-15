"""AI 미동의 쉬운 설명(12/16 E): 검증된 미리 만든 설명 → e약은요 원문 → 없으면 허가 원문 안내. DB 대신 가짜 연결."""
import asyncio

from app.apis.v1 import guide_routers as g


class Conn:
    def __init__(self, pre=None, med=None, pre_error=False):
        self.pre, self.med, self.pre_error = pre or {}, med or {}, pre_error

    async def execute_query_dict(self, sql, values):
        if sql is g.SQL_EASY_PRE:
            if self.pre_error:
                raise RuntimeError("relation does not exist")
            return self.pre.get(values[0], [])
        if sql is g.SQL_EASY_NOAI:
            return self.med.get(values[0], [])
        return []


MED = {"1": [{"item_seq": "1", "item_name": "타이레놀정500mg", "e": "<p>이 약은 감기로 인한 발열 및 통증에 사용합니다.</p>",
              "u": "성인은 1회 1~2정씩 1일 3~4회 복용합니다. 둘째 문장. 셋째 문장.", "c": "매일 세잔 이상 술을 마시는 사람은 의사와 상의하십시오."}],
       "2": [{"item_seq": "2", "item_name": "어떤전문약정", "e": None, "u": None, "c": ""}]}


def test_mfds_easy_used_verbatim_and_missing_counted():
    r = asyncio.run(g._easy_without_ai(Conn(med=MED, pre_error=True), [{"item_seq": "1"}, {"item_seq": "2"}]))
    assert r["available"] and not r["ai_generated"] and "e약은요) 원문을 보여 드려요" in r["lead"]
    it = r["items"][0]
    assert it["source"] == "MFDS_EASY" and it["use"] == "이 약은 감기로 인한 발열 및 통증에 사용합니다."
    assert "셋째" not in it["how"]
    assert "1개" in r["note"]


def test_validated_precomputed_text_wins():
    pre = {"1": [{"e": "열과 통증을 내려요.", "u": "한 번에 1~2알", "c": "술과 함께 먹지 마세요.", "generator": "LOCAL_MODEL"}]}
    r = asyncio.run(g._easy_without_ai(Conn(pre=pre, med=MED), [{"item_seq": "1"}]))
    assert r["items"][0]["source"] == "LOCAL_MODEL" and "미리 만들어" in r["note"]


def test_nothing_available_falls_back_to_declined_note():
    r = asyncio.run(g._easy_without_ai(Conn(med=MED), [{"item_seq": "2"}]))
    assert not r["available"] and "e약은요)이 없는 약" in r["note"] and "1개" in r["note"]
    assert "받으실 수 없어요" in r["lead"] and "AI 동의에 체크" in r["lead"]  # 무엇을 못 받는지와 받는 방법을 먼저 알린다
    r2 = asyncio.run(g._easy_without_ai(Conn(med=MED), []))
    assert r2["note"] == g.AI_DECLINED_NOTE
