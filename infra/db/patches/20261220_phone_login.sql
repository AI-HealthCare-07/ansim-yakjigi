-- 20261220: 휴대전화번호로도 가입·로그인할 수 있게 한다(요구사항 변경, 기능 동결 예외).
-- 이유
--   1) 고령 이용자는 이메일 주소 입력과 기억이 어렵다. 이메일과 휴대전화번호 중 하나를 골라 가입·로그인한다.
--   2) 문자 인증은 하지 않는다(시연용). 번호는 숫자만 저장한다(예: 01012345678).
--   3) 탈퇴 시 users 행 삭제로 번호도 함께 삭제된다(기존 fn_withdraw_user 그대로).
-- 실행: psql 로 한 번만 실행. 실행 전후 users 건수가 같은지 확인한다.
-- 되돌리기: 맨 아래 주석 참고(전화번호로만 가입한 회원이 있으면 되돌릴 수 없다).
BEGIN;

ALTER TABLE users ADD COLUMN IF NOT EXISTS phone TEXT;
ALTER TABLE users ALTER COLUMN email DROP NOT NULL;

ALTER TABLE users DROP CONSTRAINT IF EXISTS ck_users_phone;
ALTER TABLE users ADD CONSTRAINT ck_users_phone CHECK (phone IS NULL OR phone ~ '^01[016789][0-9]{7,8}$');

ALTER TABLE users DROP CONSTRAINT IF EXISTS ck_users_login_id;
ALTER TABLE users ADD CONSTRAINT ck_users_login_id CHECK (email IS NOT NULL OR phone IS NOT NULL);

CREATE UNIQUE INDEX IF NOT EXISTS uq_users_phone ON users (phone) WHERE phone IS NOT NULL;  -- 중복 가입 409

COMMENT ON COLUMN users.phone IS '휴대전화번호(숫자만). 이메일 대신 로그인에 사용. 문자 인증 없음(시연용)';

COMMIT;

-- 확인
-- SELECT count(*) AS users, count(phone) AS phone_users, count(*) FILTER (WHERE email IS NULL) AS no_email FROM users;
-- \d users

-- 되돌리기(전화번호로만 가입한 회원이 없을 때만)
-- BEGIN;
-- DROP INDEX IF EXISTS uq_users_phone;
-- ALTER TABLE users DROP CONSTRAINT IF EXISTS ck_users_login_id;
-- ALTER TABLE users DROP CONSTRAINT IF EXISTS ck_users_phone;
-- ALTER TABLE users ALTER COLUMN email SET NOT NULL;
-- ALTER TABLE users DROP COLUMN IF EXISTS phone;
-- COMMIT;
