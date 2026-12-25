-- 안심 약지기 - 복약이 ERD용 SQL (PostgreSQL). 실제 스키마(infra/db)에서 만들었다. 표 45개, 외래키 63개

-- 회원·동의·가족 돌봄
CREATE TABLE users (
  user_id bigint NOT NULL,
  email text UNIQUE,
  phone text UNIQUE,
  password_hash text,
  birth_year smallint NOT NULL,
  name text,
  gender text,
  status text NOT NULL,
  is_demo boolean NOT NULL,
  is_managed boolean NOT NULL,
  last_login_at timestamptz,
  created_at timestamptz NOT NULL,
  updated_at timestamptz NOT NULL,
  PRIMARY KEY (user_id)
);
COMMENT ON TABLE users IS '회원';
CREATE TABLE user_profiles (
  user_id bigint NOT NULL,
  pregnancy_status text NOT NULL,
  is_breastfeeding boolean NOT NULL,
  chronic_conditions text[] NOT NULL,
  allergies text[] NOT NULL,
  allergy_ingr_codes text[] NOT NULL,
  health_consent_log_id bigint,
  created_at timestamptz NOT NULL,
  updated_at timestamptz NOT NULL,
  PRIMARY KEY (user_id)
);
COMMENT ON TABLE user_profiles IS '건강 정보 (설계만)';
CREATE TABLE consent_logs (
  consent_log_id bigint NOT NULL,
  user_id bigint NOT NULL,
  consent_type text NOT NULL,
  action text NOT NULL,
  terms_version text NOT NULL,
  channel text NOT NULL,
  ip_hash text,
  user_agent text,
  actor_user_id bigint,
  created_at timestamptz NOT NULL,
  scope text NOT NULL,
  document_id uuid,
  PRIMARY KEY (consent_log_id)
);
COMMENT ON TABLE consent_logs IS '동의 기록';
CREATE TABLE social_accounts (
  social_account_id bigint NOT NULL,
  user_id bigint NOT NULL,
  provider text NOT NULL,
  provider_user_id text NOT NULL,
  created_at timestamptz NOT NULL,
  PRIMARY KEY (social_account_id)
);
COMMENT ON TABLE social_accounts IS '소셜 로그인 (설계만)';
CREATE TABLE auth_refresh_tokens (
  jti uuid NOT NULL,
  user_id bigint NOT NULL,
  token_hash text NOT NULL,
  issued_at timestamptz NOT NULL,
  expires_at timestamptz NOT NULL,
  revoked_at timestamptz,
  user_agent text,
  PRIMARY KEY (jti)
);
COMMENT ON TABLE auth_refresh_tokens IS '토큰 폐기 목록 (설계만)';
CREATE TABLE care_links (
  care_link_id bigint NOT NULL,
  manager_user_id bigint NOT NULL,
  subject_user_id bigint NOT NULL,
  link_type text NOT NULL,
  relation text NOT NULL,
  scope text NOT NULL,
  consent_by text NOT NULL,
  consent_method text NOT NULL,
  status text NOT NULL,
  attested_at timestamptz NOT NULL,
  expires_at timestamptz,
  landline_check text,
  facility_type text,
  facility_name text,
  facility_phone text,
  notify_phone text,
  signature_path text,
  created_at timestamptz NOT NULL,
  revoked_at timestamptz,
  revoked_by bigint,
  PRIMARY KEY (care_link_id)
);
COMMENT ON TABLE care_links IS '가족·돌봄 연결';
CREATE TABLE care_share_codes (
  care_share_code_id bigint NOT NULL,
  subject_user_id bigint NOT NULL,
  code_hash text NOT NULL,
  scope text NOT NULL,
  expires_at timestamptz NOT NULL,
  used_at timestamptz,
  failed_attempts smallint NOT NULL,
  created_at timestamptz NOT NULL,
  PRIMARY KEY (care_share_code_id)
);
COMMENT ON TABLE care_share_codes IS '공유 번호';
CREATE TABLE care_access_logs (
  care_access_log_id bigint NOT NULL,
  care_link_id bigint,
  actor_user_id bigint NOT NULL,
  subject_user_id bigint NOT NULL,
  method text NOT NULL,
  action text NOT NULL,
  created_at timestamptz NOT NULL,
  PRIMARY KEY (care_access_log_id)
);
COMMENT ON TABLE care_access_logs IS '대신 이용한 기록';
CREATE TABLE user_reports (
  report_id bigint NOT NULL,
  user_id bigint NOT NULL,
  kind text NOT NULL,
  screen text NOT NULL,
  document_id uuid,
  item_seq text,
  drug_name text,
  content text NOT NULL,
  status text NOT NULL,
  created_at timestamptz NOT NULL,
  updated_at timestamptz NOT NULL,
  PRIMARY KEY (report_id)
);
COMMENT ON TABLE user_reports IS '이용자 신고';
CREATE TABLE deletion_logs (
  deletion_id bigint NOT NULL,
  kind text NOT NULL,
  subject_hash text NOT NULL,
  deleted_counts jsonb NOT NULL,
  storage_paths text[] NOT NULL,
  created_at timestamptz NOT NULL,
  PRIMARY KEY (deletion_id)
);
COMMENT ON TABLE deletion_logs IS '삭제 기록';

-- 서류·복약 시간표
CREATE TABLE documents (
  document_id uuid NOT NULL,
  user_id bigint NOT NULL,
  consent_log_id bigint NOT NULL,
  doc_type text NOT NULL,
  source_track text NOT NULL,
  original_filename text NOT NULL,
  mime_type text NOT NULL,
  file_size_bytes integer NOT NULL,
  page_count smallint,
  file_sha256 char(64) NOT NULL,
  storage_path text,
  status text NOT NULL,
  extraction_method text,
  ocr_avg_confidence numeric,
  ocr_char_count integer,
  ocr_raw jsonb,
  patient_fp jsonb,
  structured_json jsonb,
  hospital_name text,
  visit_date date,
  diagnoses jsonb,
  error_code text,
  error_message text,
  extracted_at timestamptz,
  purge_after timestamptz,
  original_deleted_at timestamptz,
  confirmed_at timestamptz,
  created_at timestamptz NOT NULL,
  updated_at timestamptz NOT NULL,
  owner_check text NOT NULL,
  owner_confirmed_at timestamptz,
  PRIMARY KEY (document_id)
);
COMMENT ON TABLE documents IS '올린 서류';
CREATE TABLE document_items (
  item_id bigint NOT NULL,
  document_id uuid NOT NULL,
  line_no smallint NOT NULL,
  raw_text text,
  raw_drug_name text,
  raw_edi_code text,
  ocr_confidence numeric,
  drug_name text NOT NULL,
  edi_code char(9),
  dose_per_time numeric,
  dose_unit text,
  times_per_day smallint,
  total_days smallint,
  timing_text text,
  dispensed_date date,
  matched_item_seq item_seq_t(100),
  match_method text NOT NULL,
  match_score numeric,
  match_candidates jsonb,
  needs_review boolean NOT NULL,
  is_user_edited boolean NOT NULL,
  user_confirmed boolean NOT NULL,
  include_in_analysis boolean NOT NULL,
  confirmed_at timestamptz,
  created_at timestamptz NOT NULL,
  updated_at timestamptz NOT NULL,
  confirmed_by text,
  ai_excluded boolean NOT NULL,
  PRIMARY KEY (item_id)
);
COMMENT ON TABLE document_items IS '서류의 약';
CREATE TABLE ocr_typo_dictionary (
  typo_id bigint NOT NULL,
  wrong_text text NOT NULL,
  correct_text text NOT NULL,
  source text NOT NULL,
  approved boolean NOT NULL,
  hit_count integer NOT NULL,
  from_item_id bigint,
  created_at timestamptz NOT NULL,
  PRIMARY KEY (typo_id)
);
COMMENT ON TABLE ocr_typo_dictionary IS '오독 사전 (설계만)';
CREATE TABLE medication_schedules (
  schedule_id bigint NOT NULL,
  user_id bigint NOT NULL,
  document_id uuid NOT NULL,
  item_id bigint NOT NULL,
  guide_id uuid,
  slot text NOT NULL,
  meal_relation text NOT NULL,
  offset_minutes smallint,
  dose_label text NOT NULL,
  source_text text,
  mapping_rule text NOT NULL,
  start_date date,
  end_date date,
  created_at timestamptz NOT NULL,
  slot_source text NOT NULL,
  PRIMARY KEY (schedule_id)
);
COMMENT ON TABLE medication_schedules IS '복약 시간표 (설계만)';
CREATE TABLE dur_alerts (
  alert_id bigint NOT NULL,
  document_id uuid NOT NULL,
  item_id_a bigint NOT NULL,
  item_id_b bigint,
  dur_rule_id bigint NOT NULL,
  dur_type text NOT NULL,
  trigger_reason text NOT NULL,
  matched_code_a text,
  matched_code_b text,
  user_age smallint,
  created_at timestamptz NOT NULL,
  period_check_needed boolean NOT NULL,
  PRIMARY KEY (alert_id)
);
COMMENT ON TABLE dur_alerts IS '처방별 금기 경고 (설계만)';

-- 안내서·상담
CREATE TABLE guides (
  guide_id uuid NOT NULL,
  user_id bigint NOT NULL,
  document_id uuid NOT NULL,
  cache_key char(64) NOT NULL,
  status text NOT NULL,
  pii_mask_counts jsonb NOT NULL,
  input_snapshot jsonb NOT NULL,
  data_versions_used jsonb NOT NULL,
  emergency_notice text NOT NULL,
  sections jsonb NOT NULL,
  content_md text,
  disclaimer text NOT NULL,
  safety_passed boolean NOT NULL,
  removed_unsupported smallint NOT NULL,
  removed_assertive smallint NOT NULL,
  llm_model text,
  prompt_version text NOT NULL,
  latency_ms integer,
  input_tokens integer,
  output_tokens integer,
  regenerated_from uuid,
  error_code text,
  created_at timestamptz NOT NULL,
  updated_at timestamptz NOT NULL,
  PRIMARY KEY (guide_id)
);
COMMENT ON TABLE guides IS '안내서 (설계만)';
CREATE TABLE guide_feedback (
  feedback_id bigint NOT NULL,
  guide_id uuid NOT NULL,
  user_id bigint NOT NULL,
  rating smallint NOT NULL,
  comment text,
  created_at timestamptz NOT NULL,
  PRIMARY KEY (feedback_id)
);
COMMENT ON TABLE guide_feedback IS '안내서 의견 (설계만)';
CREATE TABLE evidence_citations (
  citation_id bigint NOT NULL,
  guide_id uuid,
  message_id bigint,
  ref_no smallint NOT NULL,
  source_kind text NOT NULL,
  item_seq item_seq_t(100),
  warning_id bigint,
  chunk_id bigint,
  dur_rule_id bigint,
  data_version_id bigint,
  similarity numeric,
  source_title text NOT NULL,
  source_url text,
  quoted_text text NOT NULL,
  base_date date,
  created_at timestamptz NOT NULL,
  PRIMARY KEY (citation_id)
);
COMMENT ON TABLE evidence_citations IS '근거 인용';
CREATE TABLE chat_sessions (
  session_id uuid NOT NULL,
  user_id bigint NOT NULL,
  document_id uuid,
  guide_id uuid,
  title text,
  context_snapshot jsonb NOT NULL,
  recommended_presets text[] NOT NULL,
  summary text,
  summarized_upto_msg_id bigint,
  message_count integer NOT NULL,
  status text NOT NULL,
  created_at timestamptz NOT NULL,
  last_message_at timestamptz,
  PRIMARY KEY (session_id)
);
COMMENT ON TABLE chat_sessions IS '상담방';
CREATE TABLE chat_messages (
  message_id bigint NOT NULL,
  session_id uuid NOT NULL,
  role text NOT NULL,
  input_mode text,
  preset_code text,
  content text NOT NULL,
  pii_mask_counts jsonb NOT NULL,
  safety_label text,
  safety_rule_hit text,
  is_refusal boolean NOT NULL,
  answer_status text,
  follow_up_presets text[] NOT NULL,
  visit_questions jsonb,
  disclaimer_shown boolean NOT NULL,
  llm_model text,
  latency_ms integer,
  input_tokens integer,
  output_tokens integer,
  created_at timestamptz NOT NULL,
  PRIMARY KEY (message_id)
);
COMMENT ON TABLE chat_messages IS '상담 메시지';
CREATE TABLE chat_preset_questions (
  preset_code text NOT NULL,
  category text NOT NULL,
  question_text text NOT NULL,
  show_when jsonb NOT NULL,
  sort_order smallint NOT NULL,
  is_active boolean NOT NULL,
  PRIMARY KEY (preset_code)
);
COMMENT ON TABLE chat_preset_questions IS '추천 질문';
CREATE TABLE ai_output_reports (
  report_id bigint NOT NULL,
  user_id bigint NOT NULL,
  guide_id uuid,
  message_id bigint,
  reason_code text NOT NULL,
  detail text,
  status text NOT NULL,
  resolution_note text,
  created_at timestamptz NOT NULL,
  resolved_at timestamptz,
  PRIMARY KEY (report_id)
);
COMMENT ON TABLE ai_output_reports IS 'AI 답변 신고 (설계만)';
CREATE TABLE pipeline_metrics (
  metric_id bigint NOT NULL,
  document_id uuid,
  guide_id uuid,
  session_id uuid,
  stage text NOT NULL,
  duration_ms integer NOT NULL,
  success boolean NOT NULL,
  error_code text,
  created_at timestamptz NOT NULL,
  PRIMARY KEY (metric_id)
);
COMMENT ON TABLE pipeline_metrics IS '단계별 시간 (설계만)';
CREATE TABLE kb_documents (
  kb_doc_id bigint NOT NULL,
  data_version_id bigint,
  source_org text NOT NULL,
  disease_name text NOT NULL,
  kcd_codes text[] NOT NULL,
  title text NOT NULL,
  source_url text NOT NULL UNIQUE,
  license_note text,
  raw_text text NOT NULL,
  fetched_at timestamptz NOT NULL,
  created_at timestamptz NOT NULL,
  PRIMARY KEY (kb_doc_id)
);
COMMENT ON TABLE kb_documents IS '생활 수칙 원문 (설계만)';
CREATE TABLE kb_chunks (
  chunk_id bigint NOT NULL,
  kb_doc_id bigint NOT NULL,
  chunk_no integer NOT NULL,
  section_title text,
  content text NOT NULL,
  token_count integer,
  embedding vector(384),
  embedding_model text NOT NULL,
  content_tsv tsvector,
  created_at timestamptz NOT NULL,
  PRIMARY KEY (chunk_id)
);
COMMENT ON TABLE kb_chunks IS '생활 수칙 조각 (설계만)';

-- 의약품 자료
CREATE TABLE medicines (
  item_seq varchar(100) NOT NULL,
  item_name text,
  entp_name text,
  item_eng_name text,
  entp_eng_name text,
  entp_seq text,
  entp_no text,
  item_permit_date text,
  induty text,
  prdlst_stdr_code text,
  spclty_pblc text,
  prduct_type text,
  prduct_prmisn_no text,
  item_ingr_name text,
  item_ingr_cnt text,
  big_prdt_img_url text,
  permit_kind_code text,
  cancel_date text,
  cancel_name text,
  edi_code text,
  bizrno text,
  efcy_qesitm text,
  use_method_qesitm text,
  atpn_warn_qesitm text,
  atpn_qesitm text,
  intrc_qesitm text,
  se_qesitm text,
  deposit_method_qesitm text,
  open_de text,
  update_de text,
  easy_drug_img_url text,
  item_image text,
  chart text,
  print_front text,
  print_back text,
  drug_shape text,
  color_class1 text,
  color_class2 text,
  line_front text,
  line_back text,
  leng_long text,
  leng_short text,
  thick text,
  img_regist_ts text,
  class_no text,
  class_name text,
  etc_otc_name text,
  form_code_name text,
  mark_code_front_anal text,
  mark_code_back_anal text,
  mark_code_front_img text,
  mark_code_back_img text,
  change_date text,
  bar_code text,
  material_name text,
  ee_doc_id text,
  ud_doc_id text,
  nb_doc_id text,
  insert_file text,
  storage_method text,
  valid_term text,
  reexam_target text,
  reexam_date text,
  pack_unit text,
  type_code text,
  type_name text,
  created_at timestamptz,
  updated_at timestamptz,
  PRIMARY KEY (item_seq)
);
COMMENT ON TABLE medicines IS '의약품';
CREATE TABLE medicine_edi_codes (
  id bigint NOT NULL,
  item_seq varchar(20) NOT NULL,
  edi_code varchar(20) NOT NULL,
  main_ingredient_code varchar(20),
  ingredient_group_code varchar(10),
  product_name_hira varchar(255),
  max_price integer,
  created_at timestamp,
  ingredient_source_list text,
  ingredient_in_current_list boolean,
  ingredient_code_prev text,
  ingredient_code_changed_at timestamptz,
  PRIMARY KEY (id)
);
COMMENT ON TABLE medicine_edi_codes IS '보험코드';
CREATE TABLE drug_warnings (
  warning_id bigint NOT NULL,
  item_seq item_seq_t(100) NOT NULL,
  data_version_id bigint,
  source_code text NOT NULL,
  article_seq smallint NOT NULL,
  sentence_seq smallint NOT NULL,
  article_title text NOT NULL,
  warning_type text NOT NULL,
  life_flags text[] NOT NULL,
  is_emergency boolean NOT NULL,
  sentence text NOT NULL,
  matched_terms text[] NOT NULL,
  created_at timestamptz NOT NULL,
  PRIMARY KEY (warning_id)
);
COMMENT ON TABLE drug_warnings IS '허가 주의사항';
CREATE TABLE medicine_easy_texts (
  item_seq item_seq_t(100) NOT NULL,
  efficacy text,
  usage text,
  caution text,
  generator text NOT NULL,
  model_name text,
  prompt_version text,
  source_change_date date,
  data_version_id bigint,
  validated boolean NOT NULL,
  validation_note text,
  created_at timestamptz NOT NULL,
  updated_at timestamptz NOT NULL,
  PRIMARY KEY (item_seq)
);
COMMENT ON TABLE medicine_easy_texts IS '쉬운 약 설명';
CREATE TABLE medicine_permit_detail (
  item_seq text NOT NULL,
  ee_doc_data text,
  ud_doc_data text,
  nb_doc_data text,
  main_item_ingr text,
  atc_code text,
  edi_code text,
  chart text,
  storage_method text,
  valid_term text,
  change_date text,
  source_label text NOT NULL,
  fetched_at timestamptz NOT NULL,
  PRIMARY KEY (item_seq)
);
COMMENT ON TABLE medicine_permit_detail IS '허가 상세 원문';
CREATE TABLE medicine_permit_detail_history (
  id bigint NOT NULL,
  item_seq text NOT NULL,
  content_hash text NOT NULL,
  ee_doc_data text,
  ud_doc_data text,
  nb_doc_data text,
  main_item_ingr text,
  atc_code text,
  edi_code text,
  chart text,
  storage_method text,
  valid_term text,
  change_date text,
  source_label text NOT NULL,
  fetched_at timestamptz NOT NULL,
  PRIMARY KEY (id)
);
COMMENT ON TABLE medicine_permit_detail_history IS '허가 변경 이력';
CREATE TABLE medicine_permit_flags (
  item_seq text NOT NULL,
  rare_drug_yn text,
  atc_code text,
  newdrug_class_name text,
  loaded_at timestamptz NOT NULL,
  PRIMARY KEY (item_seq)
);
COMMENT ON TABLE medicine_permit_flags IS '희귀약 표시';
CREATE TABLE medicine_permit_ingredients (
  item_seq text NOT NULL,
  m_code text NOT NULL,
  ingr_name text,
  PRIMARY KEY (item_seq, m_code)
);
COMMENT ON TABLE medicine_permit_ingredients IS '허가 원료';
CREATE TABLE medicine_std_codes (
  item_seq item_seq_t(100) NOT NULL,
  generic_code text NOT NULL,
  source_file text NOT NULL,
  loaded_at timestamptz NOT NULL,
  PRIMARY KEY (item_seq, generic_code)
);
COMMENT ON TABLE medicine_std_codes IS '일반명코드';
CREATE TABLE data_versions (
  data_version_id bigint NOT NULL,
  source_code text NOT NULL UNIQUE,
  source_name text NOT NULL,
  provider text NOT NULL,
  target_table text,
  api_endpoint_key text,
  base_label text,
  base_date date,
  fetched_at timestamptz NOT NULL,
  verified_at timestamptz,
  record_count integer,
  valid_count integer,
  is_current boolean NOT NULL,
  note text,
  created_at timestamptz NOT NULL,
  PRIMARY KEY (data_version_id)
);
COMMENT ON TABLE data_versions IS '자료 기준일';

-- DUR·심평원 자료
CREATE TABLE dur_rules (
  id bigint NOT NULL,
  dur_type varchar(30) NOT NULL,
  ingr_code_a varchar(20),
  edi_code_a varchar(20),
  ingr_name_a text,
  ingr_code_b varchar(20),
  edi_code_b varchar(20),
  ingr_name_b text,
  grade varchar(20),
  age_limit varchar(50),
  max_daily_dose varchar(100),
  max_duration_days integer,
  prohibition_content text,
  remark text,
  created_at timestamp,
  dur_rule_id bigint NOT NULL UNIQUE,
  PRIMARY KEY (id)
);
COMMENT ON TABLE dur_rules IS 'DUR 성분 규칙';
CREATE TABLE dur_api_loads (
  batch_id bigint NOT NULL,
  loaded_at timestamptz NOT NULL,
  source_dir text,
  note text,
  PRIMARY KEY (batch_id)
);
COMMENT ON TABLE dur_api_loads IS 'DUR 적재 이력';
CREATE TABLE dur_api_items (
  row_hash text NOT NULL,
  dur_type text NOT NULL,
  item_seq text NOT NULL,
  item_name text,
  ingr_code text,
  ingr_name text,
  main_ingr text,
  mix_type text,
  prohbt_content text,
  remark text,
  effect_name text,
  notification_date text,
  change_date text,
  class_code text,
  etc_otc_name text,
  entp_name text,
  first_batch bigint,
  last_batch bigint,
  PRIMARY KEY (row_hash)
);
COMMENT ON TABLE dur_api_items IS 'DUR 품목 금기·주의';
CREATE TABLE dur_api_pairs (
  row_hash text NOT NULL,
  dur_seq text,
  item_seq_a text NOT NULL,
  ingr_code_a text,
  main_ingr_a text,
  item_seq_b text,
  ingr_code_b text,
  main_ingr_b text,
  prohbt_content text,
  remark text,
  notification_date text,
  change_date_a text,
  change_date_b text,
  first_batch bigint,
  last_batch bigint,
  PRIMARY KEY (row_hash)
);
COMMENT ON TABLE dur_api_pairs IS 'DUR 병용 금기 쌍';
CREATE TABLE benefit_list_versions (
  list_month text NOT NULL,
  base_date date NOT NULL,
  source_file text NOT NULL,
  sheet_name text,
  row_count integer NOT NULL,
  loaded_at timestamptz NOT NULL,
  PRIMARY KEY (list_month)
);
COMMENT ON TABLE benefit_list_versions IS '급여목록 판';
CREATE TABLE benefit_list_entries (
  list_month text NOT NULL,
  edi_code text NOT NULL,
  main_ingredient_code text,
  same_form_code text,
  ingredient_name text,
  product_name text,
  company_name text,
  note text,
  PRIMARY KEY (list_month, edi_code)
);
COMMENT ON TABLE benefit_list_entries IS '급여목록 항목';
CREATE TABLE approval_check_drugs (
  id bigint NOT NULL,
  category text NOT NULL,
  match_kind text NOT NULL,
  match_value text NOT NULL,
  source_title text NOT NULL,
  source_note text,
  loaded_at timestamptz NOT NULL,
  PRIMARY KEY (id)
);
COMMENT ON TABLE approval_check_drugs IS '승인 확인 약';
CREATE TABLE drug_max_dose (
  row_hash text NOT NULL,
  cpnt_cd text,
  cpnt_kor_nm text,
  cpnt_eng_nm text,
  foml_cd text,
  foml_nm text,
  route text,
  max_qy_unit text,
  max_qy numeric,
  loaded_at timestamptz NOT NULL,
  PRIMARY KEY (row_hash)
);
COMMENT ON TABLE drug_max_dose IS '1일 최대 용량 (설계만)';
CREATE TABLE drug_reevaluation (
  row_hash text NOT NULL,
  entp_name text,
  entp_no text,
  bizrno text,
  item_name text,
  item_no text,
  class_no_nm text,
  item_permit_date text,
  submit_doc_nm text,
  reevalt_year text,
  result_date text,
  loaded_at timestamptz NOT NULL,
  item_seq varchar(100),
  link_method text,
  PRIMARY KEY (row_hash)
);
COMMENT ON TABLE drug_reevaluation IS '재평가 약 (설계만)';
CREATE TABLE kcd_codes (
  sick_cd text NOT NULL,
  name_ko text NOT NULL,
  name_en text,
  complete_flag text,
  main_flag text,
  cdd_class text,
  sex_flag text,
  max_age smallint,
  min_age smallint,
  oriental_type text,
  source_label text NOT NULL,
  loaded_at timestamptz NOT NULL,
  PRIMARY KEY (sick_cd)
);
COMMENT ON TABLE kcd_codes IS '질병분류기호';

-- 외래키
ALTER TABLE medicine_edi_codes ADD CONSTRAINT fk_01_medicine_edi_codes_item_seq FOREIGN KEY (item_seq) REFERENCES medicines (item_seq) ON UPDATE CASCADE ON DELETE CASCADE;
ALTER TABLE auth_refresh_tokens ADD CONSTRAINT fk_02_auth_refresh_tokens_user_id FOREIGN KEY (user_id) REFERENCES users (user_id) ON DELETE CASCADE;
ALTER TABLE medication_schedules ADD CONSTRAINT fk_03_medication_schedules_guide_id FOREIGN KEY (guide_id) REFERENCES guides (guide_id) ON DELETE SET NULL;
ALTER TABLE social_accounts ADD CONSTRAINT fk_04_social_accounts_user_id FOREIGN KEY (user_id) REFERENCES users (user_id) ON DELETE CASCADE;
ALTER TABLE consent_logs ADD CONSTRAINT fk_05_consent_logs_user_id FOREIGN KEY (user_id) REFERENCES users (user_id) ON DELETE CASCADE;
ALTER TABLE consent_logs ADD CONSTRAINT fk_06_consent_logs_actor_user_id FOREIGN KEY (actor_user_id) REFERENCES users (user_id) ON DELETE SET NULL;
ALTER TABLE user_profiles ADD CONSTRAINT fk_07_user_profiles_user_id FOREIGN KEY (user_id) REFERENCES users (user_id) ON DELETE CASCADE;
ALTER TABLE user_profiles ADD CONSTRAINT fk_08_user_profiles_health_consent_log_id FOREIGN KEY (health_consent_log_id) REFERENCES consent_logs (consent_log_id) ON DELETE SET NULL;
ALTER TABLE benefit_list_entries ADD CONSTRAINT fk_09_benefit_list_entries_list_month FOREIGN KEY (list_month) REFERENCES benefit_list_versions (list_month);
ALTER TABLE documents ADD CONSTRAINT fk_10_documents_user_id FOREIGN KEY (user_id) REFERENCES users (user_id) ON DELETE CASCADE;
ALTER TABLE documents ADD CONSTRAINT fk_11_documents_consent_log_id FOREIGN KEY (consent_log_id) REFERENCES consent_logs (consent_log_id);
ALTER TABLE ocr_typo_dictionary ADD CONSTRAINT fk_12_ocr_typo_dictionary_from_item_id FOREIGN KEY (from_item_id) REFERENCES document_items (item_id) ON DELETE SET NULL;
ALTER TABLE document_items ADD CONSTRAINT fk_13_document_items_document_id FOREIGN KEY (document_id) REFERENCES documents (document_id) ON DELETE CASCADE;
ALTER TABLE document_items ADD CONSTRAINT fk_14_document_items_matched_item_seq FOREIGN KEY (matched_item_seq) REFERENCES medicines (item_seq) ON UPDATE CASCADE ON DELETE SET NULL;
ALTER TABLE medication_schedules ADD CONSTRAINT fk_15_medication_schedules_user_id FOREIGN KEY (user_id) REFERENCES users (user_id) ON DELETE CASCADE;
ALTER TABLE medication_schedules ADD CONSTRAINT fk_16_medication_schedules_document_id FOREIGN KEY (document_id) REFERENCES documents (document_id) ON DELETE CASCADE;
ALTER TABLE medication_schedules ADD CONSTRAINT fk_17_medication_schedules_item_id FOREIGN KEY (item_id) REFERENCES document_items (item_id) ON DELETE CASCADE;
ALTER TABLE drug_warnings ADD CONSTRAINT fk_18_drug_warnings_item_seq FOREIGN KEY (item_seq) REFERENCES medicines (item_seq) ON UPDATE CASCADE ON DELETE CASCADE;
ALTER TABLE drug_warnings ADD CONSTRAINT fk_19_drug_warnings_data_version_id FOREIGN KEY (data_version_id) REFERENCES data_versions (data_version_id) ON DELETE SET NULL;
ALTER TABLE dur_alerts ADD CONSTRAINT fk_20_dur_alerts_document_id FOREIGN KEY (document_id) REFERENCES documents (document_id) ON DELETE CASCADE;
ALTER TABLE dur_alerts ADD CONSTRAINT fk_21_dur_alerts_item_id_a FOREIGN KEY (item_id_a) REFERENCES document_items (item_id) ON DELETE CASCADE;
ALTER TABLE dur_alerts ADD CONSTRAINT fk_22_dur_alerts_item_id_b FOREIGN KEY (item_id_b) REFERENCES document_items (item_id) ON DELETE CASCADE;
ALTER TABLE dur_alerts ADD CONSTRAINT fk_23_dur_alerts_dur_rule_id FOREIGN KEY (dur_rule_id) REFERENCES dur_rules (dur_rule_id) ON DELETE CASCADE;
ALTER TABLE kb_documents ADD CONSTRAINT fk_24_kb_documents_data_version_id FOREIGN KEY (data_version_id) REFERENCES data_versions (data_version_id) ON DELETE SET NULL;
ALTER TABLE kb_chunks ADD CONSTRAINT fk_25_kb_chunks_kb_doc_id FOREIGN KEY (kb_doc_id) REFERENCES kb_documents (kb_doc_id) ON DELETE CASCADE;
ALTER TABLE guides ADD CONSTRAINT fk_26_guides_user_id FOREIGN KEY (user_id) REFERENCES users (user_id) ON DELETE CASCADE;
ALTER TABLE guides ADD CONSTRAINT fk_27_guides_document_id FOREIGN KEY (document_id) REFERENCES documents (document_id) ON DELETE CASCADE;
ALTER TABLE guides ADD CONSTRAINT fk_28_guides_regenerated_from FOREIGN KEY (regenerated_from) REFERENCES guides (guide_id) ON DELETE SET NULL;
ALTER TABLE guide_feedback ADD CONSTRAINT fk_29_guide_feedback_guide_id FOREIGN KEY (guide_id) REFERENCES guides (guide_id) ON DELETE CASCADE;
ALTER TABLE guide_feedback ADD CONSTRAINT fk_30_guide_feedback_user_id FOREIGN KEY (user_id) REFERENCES users (user_id) ON DELETE CASCADE;
ALTER TABLE chat_sessions ADD CONSTRAINT fk_31_chat_sessions_user_id FOREIGN KEY (user_id) REFERENCES users (user_id) ON DELETE CASCADE;
ALTER TABLE chat_sessions ADD CONSTRAINT fk_32_chat_sessions_document_id FOREIGN KEY (document_id) REFERENCES documents (document_id) ON DELETE CASCADE;
ALTER TABLE chat_sessions ADD CONSTRAINT fk_33_chat_sessions_guide_id FOREIGN KEY (guide_id) REFERENCES guides (guide_id) ON DELETE SET NULL;
ALTER TABLE chat_messages ADD CONSTRAINT fk_34_chat_messages_session_id FOREIGN KEY (session_id) REFERENCES chat_sessions (session_id) ON DELETE CASCADE;
ALTER TABLE chat_messages ADD CONSTRAINT fk_35_chat_messages_preset_code FOREIGN KEY (preset_code) REFERENCES chat_preset_questions (preset_code) ON DELETE SET NULL;
ALTER TABLE evidence_citations ADD CONSTRAINT fk_36_evidence_citations_guide_id FOREIGN KEY (guide_id) REFERENCES guides (guide_id) ON DELETE CASCADE;
ALTER TABLE evidence_citations ADD CONSTRAINT fk_37_evidence_citations_message_id FOREIGN KEY (message_id) REFERENCES chat_messages (message_id) ON DELETE CASCADE;
ALTER TABLE evidence_citations ADD CONSTRAINT fk_38_evidence_citations_item_seq FOREIGN KEY (item_seq) REFERENCES medicines (item_seq) ON UPDATE CASCADE ON DELETE SET NULL;
ALTER TABLE evidence_citations ADD CONSTRAINT fk_39_evidence_citations_warning_id FOREIGN KEY (warning_id) REFERENCES drug_warnings (warning_id) ON DELETE SET NULL;
ALTER TABLE evidence_citations ADD CONSTRAINT fk_40_evidence_citations_chunk_id FOREIGN KEY (chunk_id) REFERENCES kb_chunks (chunk_id) ON DELETE SET NULL;
ALTER TABLE evidence_citations ADD CONSTRAINT fk_41_evidence_citations_dur_rule_id FOREIGN KEY (dur_rule_id) REFERENCES dur_rules (dur_rule_id) ON DELETE SET NULL;
ALTER TABLE evidence_citations ADD CONSTRAINT fk_42_evidence_citations_data_version_id FOREIGN KEY (data_version_id) REFERENCES data_versions (data_version_id) ON DELETE SET NULL;
ALTER TABLE ai_output_reports ADD CONSTRAINT fk_43_ai_output_reports_user_id FOREIGN KEY (user_id) REFERENCES users (user_id) ON DELETE CASCADE;
ALTER TABLE ai_output_reports ADD CONSTRAINT fk_44_ai_output_reports_guide_id FOREIGN KEY (guide_id) REFERENCES guides (guide_id) ON DELETE CASCADE;
ALTER TABLE ai_output_reports ADD CONSTRAINT fk_45_ai_output_reports_message_id FOREIGN KEY (message_id) REFERENCES chat_messages (message_id) ON DELETE CASCADE;
ALTER TABLE pipeline_metrics ADD CONSTRAINT fk_46_pipeline_metrics_document_id FOREIGN KEY (document_id) REFERENCES documents (document_id) ON DELETE SET NULL;
ALTER TABLE pipeline_metrics ADD CONSTRAINT fk_47_pipeline_metrics_guide_id FOREIGN KEY (guide_id) REFERENCES guides (guide_id) ON DELETE SET NULL;
ALTER TABLE pipeline_metrics ADD CONSTRAINT fk_48_pipeline_metrics_session_id FOREIGN KEY (session_id) REFERENCES chat_sessions (session_id) ON DELETE SET NULL;
ALTER TABLE consent_logs ADD CONSTRAINT fk_49_consent_logs_document_id FOREIGN KEY (document_id) REFERENCES documents (document_id) ON DELETE SET NULL;
ALTER TABLE care_links ADD CONSTRAINT fk_50_care_links_manager_user_id FOREIGN KEY (manager_user_id) REFERENCES users (user_id) ON DELETE CASCADE;
ALTER TABLE care_links ADD CONSTRAINT fk_51_care_links_subject_user_id FOREIGN KEY (subject_user_id) REFERENCES users (user_id) ON DELETE CASCADE;
ALTER TABLE care_share_codes ADD CONSTRAINT fk_52_care_share_codes_subject_user_id FOREIGN KEY (subject_user_id) REFERENCES users (user_id) ON DELETE CASCADE;
ALTER TABLE care_access_logs ADD CONSTRAINT fk_53_care_access_logs_care_link_id FOREIGN KEY (care_link_id) REFERENCES care_links (care_link_id) ON DELETE CASCADE;
ALTER TABLE care_access_logs ADD CONSTRAINT fk_54_care_access_logs_subject_user_id FOREIGN KEY (subject_user_id) REFERENCES users (user_id) ON DELETE CASCADE;
ALTER TABLE user_reports ADD CONSTRAINT fk_55_user_reports_user_id FOREIGN KEY (user_id) REFERENCES users (user_id) ON DELETE CASCADE;
ALTER TABLE user_reports ADD CONSTRAINT fk_56_user_reports_document_id FOREIGN KEY (document_id) REFERENCES documents (document_id) ON DELETE SET NULL;
ALTER TABLE dur_api_items ADD CONSTRAINT fk_57_dur_api_items_first_batch FOREIGN KEY (first_batch) REFERENCES dur_api_loads (batch_id);
ALTER TABLE dur_api_items ADD CONSTRAINT fk_58_dur_api_items_last_batch FOREIGN KEY (last_batch) REFERENCES dur_api_loads (batch_id);
ALTER TABLE dur_api_pairs ADD CONSTRAINT fk_59_dur_api_pairs_first_batch FOREIGN KEY (first_batch) REFERENCES dur_api_loads (batch_id);
ALTER TABLE dur_api_pairs ADD CONSTRAINT fk_60_dur_api_pairs_last_batch FOREIGN KEY (last_batch) REFERENCES dur_api_loads (batch_id);
ALTER TABLE drug_reevaluation ADD CONSTRAINT fk_61_drug_reevaluation_item_seq FOREIGN KEY (item_seq) REFERENCES medicines (item_seq) ON UPDATE CASCADE ON DELETE SET NULL;
ALTER TABLE medicine_easy_texts ADD CONSTRAINT fk_62_medicine_easy_texts_item_seq FOREIGN KEY (item_seq) REFERENCES medicines (item_seq) ON UPDATE CASCADE ON DELETE CASCADE;
ALTER TABLE medicine_easy_texts ADD CONSTRAINT fk_63_medicine_easy_texts_data_version_id FOREIGN KEY (data_version_id) REFERENCES data_versions (data_version_id) ON DELETE SET NULL;
