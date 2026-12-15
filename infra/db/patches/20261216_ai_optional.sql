-- 20261216: AI 사용(국외 이전)을 선택 동의로 분리하고, 약별 쉬운 설명을 미리 만들어 두는 표를 추가한다.
-- 이유
--   1) 국외 이전 근거를 처리위탁 공개(개인정보 보호법 제28조의8 제1항 제3호)에서 별도 선택 동의(제1항 제1호)로 바꾼다.
--      요구사항 USR-004 변경(2026-12-16). 동의하지 않은 이용자의 서류 글자는 외부 AI로 보내지 않는다.
--   2) AI 사용에 동의하지 않은 이용자에게도 쉬운 약 설명을 주기 위해, 공개 자료(식약처 허가 문서)만으로
--      약마다 미리 만든 설명을 저장한다. 이용자 정보는 이 표에 들어가지 않는다.
-- 실행: psql 로 한 번만 실행. 실행 전후 consent_logs·data_versions 건수가 같은지 확인한다.
-- 되돌리기: 맨 아래 주석 참고.
BEGIN;

-- 1) 동의 종류에 AI_CROSS_BORDER(선택) 추가
ALTER TABLE consent_logs DROP CONSTRAINT IF EXISTS ck_consent_type;
ALTER TABLE consent_logs ADD CONSTRAINT ck_consent_type CHECK (consent_type IN (
  'TERMS', 'PRIVACY', 'HEALTH_SENSITIVE', 'DOCUMENT_PROCESSING',
  'AI_CROSS_BORDER'   -- [선택] AI 사용을 위한 국외 이전(Anthropic, 미국). 문서마다 기록(scope=DOCUMENT)
));

-- 2) 자료 출처에 자체 생성 쉬운 설명 추가
ALTER TABLE data_versions DROP CONSTRAINT IF EXISTS ck_data_versions_source;
ALTER TABLE data_versions ADD CONSTRAINT ck_data_versions_source CHECK (source_code IN (
  'MFDS_PERMIT', 'MFDS_EASY', 'MFDS_PILL', 'HIRA_EDI_INGR', 'MFDS_DUR', 'KDCA_HEALTHINFO', 'WARNING_LEXICON',
  'EASY_GENERATED'    -- 약별 쉬운 설명(공개 자료로 미리 생성, 자체 모델·e약은요·분류명 사전)
));

-- 3) 약별 쉬운 설명(미리 생성). 공개 자료만으로 만들며 회원·문서 정보는 담지 않는다.
CREATE TABLE IF NOT EXISTS medicine_easy_texts (
  item_seq           item_seq_t  PRIMARY KEY REFERENCES medicines (item_seq) ON UPDATE CASCADE ON DELETE CASCADE,
  efficacy           TEXT,                                  -- 쓰임
  usage              TEXT,                                  -- 먹는 법
  caution            TEXT,                                  -- 주의
  generator          TEXT        NOT NULL,                  -- 만든 방법
  model_name         TEXT,                                  -- 자체 모델 이름·버전(LOCAL_MODEL일 때)
  prompt_version     TEXT,
  source_change_date DATE,                                  -- 근거 허가 문서의 변경일(바뀌면 다시 만든다)
  data_version_id    BIGINT      REFERENCES data_versions (data_version_id) ON DELETE SET NULL,
  validated          BOOLEAN     NOT NULL DEFAULT false,    -- 검증기(숫자·근거 대조) 통과 여부. 화면에는 true만 쓴다
  validation_note    TEXT,
  created_at         TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at         TIMESTAMPTZ NOT NULL DEFAULT now(),
  CONSTRAINT ck_easy_generator CHECK (generator IN (
    'LOCAL_MODEL',    -- 서버 밖으로 나가지 않는 자체 학습 모델
    'MFDS_EASY',      -- 식약처 e약은요 문장
    'CLASS_DICT'      -- 효능군 분류명 쉬운 말 사전(규칙)
  ))
);
CREATE INDEX IF NOT EXISTS idx_easy_validated ON medicine_easy_texts (item_seq) WHERE validated;
DROP TRIGGER IF EXISTS trg_medicine_easy_texts_updated_at ON medicine_easy_texts;
CREATE TRIGGER trg_medicine_easy_texts_updated_at BEFORE UPDATE ON medicine_easy_texts
  FOR EACH ROW EXECUTE FUNCTION fn_set_updated_at();

COMMIT;

-- 되돌리기(필요할 때만):
-- BEGIN;
-- DROP TABLE IF EXISTS medicine_easy_texts;
-- DELETE FROM consent_logs WHERE consent_type = 'AI_CROSS_BORDER';  -- 기록을 지우므로 꼭 필요할 때만
-- ALTER TABLE consent_logs DROP CONSTRAINT ck_consent_type;
-- ALTER TABLE consent_logs ADD CONSTRAINT ck_consent_type CHECK (consent_type IN ('TERMS','PRIVACY','HEALTH_SENSITIVE','DOCUMENT_PROCESSING'));
-- COMMIT;
