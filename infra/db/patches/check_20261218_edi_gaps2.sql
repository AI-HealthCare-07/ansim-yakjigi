-- 12/18 EDI 점검 2차(읽기만): 숫자 아닌 9자리 코드 127개의 모양, EDI 없는 판매 중 약의 구성, DUR 고아 행
BEGIN;
\echo '== A) 숫자가 아닌 9자리 EDI 보기(앞 12개)와 모양별 개수'
SELECT e.edi_code, e.item_seq, left(m.item_name, 28) AS item_name, m.spclty_pblc
  FROM medicine_edi_codes e JOIN medicines m ON m.item_seq = e.item_seq
 WHERE e.edi_code !~ '^[0-9]+$' LIMIT 12;
SELECT regexp_replace(edi_code, '[0-9]', '9', 'g') AS shape, count(*) FROM medicine_edi_codes
 WHERE edi_code !~ '^[0-9]+$' GROUP BY 1 ORDER BY 2 DESC LIMIT 8;

\echo '== B) EDI 없는 판매 중 약: 전문/일반·완제/원료 구성'
SELECT m.spclty_pblc, m.prduct_type, count(*)
  FROM v_active_medicines a JOIN medicines m ON m.item_seq = a.item_seq
 WHERE NOT EXISTS (SELECT 1 FROM medicine_edi_codes e WHERE e.item_seq = a.item_seq)
 GROUP BY 1, 2 ORDER BY 3 DESC LIMIT 10;

\echo '== C) 배지가 안 붙는 DUR 23행: 품목명'
SELECT a.dur_type, a.item_seq, left(a.item_name, 30) AS item_name
  FROM dur_api_items a WHERE NOT EXISTS (SELECT 1 FROM medicines m WHERE m.item_seq::text = a.item_seq)
 ORDER BY 1 LIMIT 25;
ROLLBACK;
