"""수유부 주의(DUR) → dur_api_items(dur_type='수유부주의') 패치 SQL 만들기(12/18).
원본: data/raw/dur_lactation/수유부주의_utf8.csv (한국의약품안전관리원, 2025-11-27 공고분까지, 667제품)
안내서는 dur_api_items 를 품목(item_seq)별로 읽어 DUR 배지로 보여 준다(임부금기·노인주의와 같은 자리).
제품코드(보험 EDI 9자리) → medicine_edi_codes.edi_code → item_seq 로 연결하고, 안 되면 제품명이 정확히 같은 품목으로 연결한다.
  python3 scripts/gen_lactation_patch.py > infra/db/patches/20261218_dur_lactation.sql
"""
import csv


def q(s):
    s = (s or "").strip()
    return "NULL" if not s else "'" + s.replace("'", "''") + "'"


rows = list(csv.DictReader(open("data/raw/dur_lactation/수유부주의_utf8.csv", encoding="utf-8")))
vals = ",\n".join(
    f"  ({q(r['제품코드'])}, {q(r['제품명'])}, {q(r['주성분코드'])}, {q(r['성분명'])}, {q(r['업체명'])}, {q(r['비고'])}, {q(r['공고일자'])})"
    for r in rows)
print(f"""-- 12/18 수유부 주의 DUR 적재: {len(rows)}제품 (scripts/gen_lactation_patch.py 로 생성)
-- 출처: 공공데이터포털 15131932, 한국의약품안전관리원_수유부주의_20251127.csv
-- 넣는 곳: dur_api_items(dur_type='수유부주의'). 안내서 DUR 배지로 '수유부 주의'가 보인다(임부금기와 같은 방식).
-- 연결: 제품코드(EDI, 8자리는 앞에 0을 붙여 9자리로) → medicine_edi_codes → item_seq. 원문에 주의 문장이 없어 prohbt_content 는 비우고,
--       화면은 유형 설명만 보여 준다(문장을 지어내지 않음).
-- 여러 번 실행해도 결과가 같다. 되돌리기: DELETE FROM dur_api_items WHERE dur_type='수유부주의';
BEGIN;

CREATE TEMP TABLE tmp_lactation (edi TEXT, product TEXT, ingr_code TEXT, ingr_name TEXT, entp TEXT, note TEXT, notice_date TEXT) ON COMMIT DROP;
INSERT INTO tmp_lactation VALUES
{vals};

DELETE FROM dur_api_items WHERE dur_type = '수유부주의';

INSERT INTO dur_api_items (row_hash, dur_type, item_seq, item_name, ingr_code, ingr_name, main_ingr,
                           prohbt_content, remark, notification_date, entp_name)
SELECT DISTINCT ON (e.item_seq)
       md5('수유부주의|' || e.item_seq), '수유부주의', e.item_seq, t.product, NULL, t.ingr_name, t.ingr_code,
       NULL, t.note, t.notice_date, t.entp
  FROM tmp_lactation t
  JOIN medicine_edi_codes e ON e.edi_code = lpad(t.edi, 9, '0')  -- 원본에서 앞자리 0이 빠진 8자리 코드 보정
 ORDER BY e.item_seq, t.notice_date DESC;

-- 이름 보조 연결(12/18): EDI가 우리 DB에 없거나 바뀐 제품은 제품명('_'·'(' 앞부분)이 우리 DB 품목명과 '정확히 같을' 때만 연결한다.
--   예: 알리덤연질캡슐10밀리그램, 이마벡정100밀리그램, 메게시아현탁액. 앞부분만 같은 다른 약(론서프정15↔150)은 잡지 않는다.
INSERT INTO dur_api_items (row_hash, dur_type, item_seq, item_name, ingr_code, ingr_name, main_ingr,
                           prohbt_content, remark, notification_date, entp_name)
SELECT DISTINCT ON (m.item_seq)
       md5('수유부주의|' || m.item_seq::text), '수유부주의', m.item_seq::text, t.product, NULL, t.ingr_name, t.ingr_code,
       NULL, t.note, t.notice_date, t.entp
  FROM tmp_lactation t
  JOIN medicines m ON btrim(split_part(m.item_name, '(', 1)) = btrim(split_part(split_part(t.product, '_', 1), '(', 1))
 WHERE NOT EXISTS (SELECT 1 FROM medicine_edi_codes e WHERE e.edi_code = lpad(t.edi, 9, '0'))
 ORDER BY m.item_seq, t.notice_date DESC
ON CONFLICT (row_hash) DO NOTHING;

-- 확인: 원본 제품 수, 연결된 품목 수, EDI·이름 둘 다 안 된 제품 수와 목록(사람이 확인)
SELECT count(*) AS source_products FROM tmp_lactation;
SELECT count(*) AS loaded_items FROM dur_api_items WHERE dur_type = '수유부주의';
SELECT t.edi, left(t.product, 40) AS still_unmatched FROM tmp_lactation t
 WHERE NOT EXISTS (SELECT 1 FROM medicine_edi_codes e WHERE e.edi_code = lpad(t.edi, 9, '0'))
   AND NOT EXISTS (SELECT 1 FROM medicines m
                    WHERE btrim(split_part(m.item_name, '(', 1)) = btrim(split_part(split_part(t.product, '_', 1), '(', 1)));

COMMIT;""")
