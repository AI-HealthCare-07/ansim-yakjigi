-- 12/18 EDI 코드 빈틈 전체 점검(읽기만, 끝에 ROLLBACK). 처방전 매칭 fn_match_by_edi 는 medicine_edi_codes 의 9자리 '정확히 같은 값'만 찾는다.
BEGIN;

\echo '== 1) medicine_edi_codes: 코드 길이·숫자 아닌 값 (9자리 숫자가 아니면 매칭 안 됨)'
SELECT length(edi_code) AS len, (edi_code ~ '^[0-9]+$') AS digits_only, count(*)
  FROM medicine_edi_codes GROUP BY 1, 2 ORDER BY 1, 2;

\echo '== 2) medicines.edi_code (쉼표 목록): 코드 길이 분포'
WITH c AS (SELECT m.item_seq, btrim(x) AS code FROM medicines m, unnest(string_to_array(m.edi_code, ',')) x WHERE btrim(x) <> '')
SELECT length(code) AS len, (code ~ '^[0-9]+$') AS digits_only, count(*) FROM c GROUP BY 1, 2 ORDER BY 1, 2;

\echo '== 3) medicines 에는 있는데 medicine_edi_codes 에 없는 EDI (처방전 EDI 매칭에서 놓치는 코드)'
WITH c AS (SELECT m.item_seq, btrim(x) AS code FROM medicines m, unnest(string_to_array(m.edi_code, ',')) x WHERE btrim(x) <> '')
SELECT count(*) AS missing_codes, count(DISTINCT item_seq) AS items,
       count(*) FILTER (WHERE EXISTS (SELECT 1 FROM v_active_medicines a WHERE a.item_seq = c.item_seq)) AS missing_codes_active
  FROM c WHERE NOT EXISTS (SELECT 1 FROM medicine_edi_codes e WHERE e.edi_code = lpad(c.code, 9, '0'));
WITH c AS (SELECT m.item_seq, m.item_name, btrim(x) AS code FROM medicines m, unnest(string_to_array(m.edi_code, ',')) x WHERE btrim(x) <> '')
SELECT c.code, c.item_seq, left(c.item_name, 30) AS item_name FROM c
 WHERE NOT EXISTS (SELECT 1 FROM medicine_edi_codes e WHERE e.edi_code = lpad(c.code, 9, '0'))
   AND EXISTS (SELECT 1 FROM v_active_medicines a WHERE a.item_seq = c.item_seq)
 LIMIT 10;

\echo '== 4) 판매 중인 약인데 EDI 가 어디에도 없는 품목 (이름 검색으로만 찾을 수 있음)'
SELECT count(*) AS active_items,
       count(*) FILTER (WHERE NOT EXISTS (SELECT 1 FROM medicine_edi_codes e WHERE e.item_seq = a.item_seq)) AS no_edi_row,
       count(*) FILTER (WHERE NOT EXISTS (SELECT 1 FROM medicine_edi_codes e WHERE e.item_seq = a.item_seq)
                          AND coalesce(btrim(m.edi_code), '') = '') AS no_edi_anywhere
  FROM v_active_medicines a JOIN medicines m ON m.item_seq = a.item_seq;

\echo '== 5) medicine_edi_codes 의 item_seq 가 medicines 에 없는 행 (고아)'
SELECT count(*) AS orphan_rows FROM medicine_edi_codes e WHERE NOT EXISTS (SELECT 1 FROM medicines m WHERE m.item_seq = e.item_seq);

\echo '== 6) 같은 EDI 가 여러 품목에 걸린 경우 (자동 확정 위험)'
SELECT count(*) AS shared_codes FROM (SELECT edi_code FROM medicine_edi_codes GROUP BY 1 HAVING count(DISTINCT item_seq) > 1) s;

\echo '== 7) dur_rules.edi_code_a 길이 (값이 있는 경우)'
SELECT length(edi_code_a) AS len, count(*) FROM dur_rules WHERE coalesce(edi_code_a, '') <> '' GROUP BY 1 ORDER BY 1;

\echo '== 8) dur_api_items 의 item_seq 가 medicines 에 없는 행 (배지가 안 붙는 DUR)'
SELECT dur_type, count(*) AS orphan FROM dur_api_items a
 WHERE NOT EXISTS (SELECT 1 FROM medicines m WHERE m.item_seq::text = a.item_seq) GROUP BY 1 ORDER BY 2 DESC;

ROLLBACK;
