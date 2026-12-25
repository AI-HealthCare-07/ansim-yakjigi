"""AI 미동의 쉬운 설명: 검증된 미리 만든 설명 → 허가 문서를 정해 둔 쉬운 문장으로(12/25). DB 대신 가짜 연결."""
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


def test_every_drug_gets_short_text_and_original_is_kept():
    r = asyncio.run(g._easy_without_ai(Conn(med=MED, pre_error=True), [{"item_seq": "1"}, {"item_seq": "2"}]))
    assert r["available"] and not r["ai_generated"] and r["ai_option"] == ""
    it = r["items"][0]
    assert it["source"] == "RULE" and it["use"] == "열, 통증에 쓰는 약입니다."
    assert it["detail"]["efficacy"] == "이 약은 감기로 인한 발열 및 통증에 사용합니다."  # 원문은 그대로
    assert "1개" in r["note"]


def test_prescription_drug_without_easy_drug_info():
    """전문의약품은 e약은요가 없어 'AI 없이'에서는 설명이 아예 없던 문제(12/25)."""
    med = {"3": [{"item_seq": "3", "item_name": "가나정", "e": None, "u": None, "c": "",
                  "ee": "<DOC><SECTION><ARTICLE><PARAGRAPH>본태성 고혈압</PARAGRAPH></ARTICLE></SECTION></DOC>",
                  "ud": "<DOC><SECTION><ARTICLE><PARAGRAPH>성인 : 1일 1회 1정을 경구투여한다.</PARAGRAPH></ARTICLE></SECTION></DOC>",
                  "nb": '<DOC><SECTION><ARTICLE title="4. 일반적 주의"><PARAGRAPH>어지럼이 나타날 수 있으므로 자동차 운전 등 기계 조작에 주의한다.</PARAGRAPH></ARTICLE></SECTION></DOC>'}]}
    it = asyncio.run(g._easy_without_ai(Conn(med=med), [{"item_seq": "3"}]))["items"][0]
    assert it["use"] == "고혈압에 쓰는 약입니다." and it["how"] == "보통 하루 1번 먹습니다."
    assert "운전" in it["caution"] and "자동차 운전" in it["detail"]["cautions"][0]


def test_validated_precomputed_text_wins():
    pre = {"1": [{"e": "열과 통증을 내려요.", "u": "한 번에 1~2알", "c": "술과 함께 먹지 마세요.", "generator": "LOCAL_MODEL"}]}
    r = asyncio.run(g._easy_without_ai(Conn(pre=pre, med=MED), [{"item_seq": "1"}]))
    assert r["items"][0]["source"] == "LOCAL_MODEL" and "미리 만들어" in r["note"]


def test_nothing_available_falls_back_to_declined_note():
    r = asyncio.run(g._easy_without_ai(Conn(med=MED), [{"item_seq": "2"}]))
    assert not r["available"] and r["lead"] == "올리신 약은 아직 쉬운 약 설명이 없어요."
    assert "AI" not in r["lead"] and "약마다 있는 허가 정보" in r["note"]  # 본문에는 약에 대한 사실만
    assert all(w not in r["lead"] for w in ("받으실 수 없", "받을 수 없"))
    r2 = asyncio.run(g._easy_without_ai(Conn(med=MED), []))
    assert r2["note"] == g.AI_DECLINED_NOTE
