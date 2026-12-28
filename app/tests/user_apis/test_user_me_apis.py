from httpx import ASGITransport, AsyncClient
from starlette import status
from tortoise.contrib.test import TestCase

from app.main import app


class TestUserMeApis(TestCase):
    async def test_get_user_me_success(self):
        # 사용자 등록 및 로그인
        email = "me@example.com"
        signup_data = {
            "email": email,
            "password": "Password123!",
            "name": "내정보테스터",
            "gender": "F",
            "birth_date": "1992-02-02",
        }
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            await client.post("/api/v1/auth/signup", json=signup_data)

            login_response = await client.post("/api/v1/auth/login", json={"email": email, "password": "Password123!"})
            access_token = login_response.json()["access_token"]

            # 내 정보 조회
            headers = {"Authorization": f"Bearer {access_token}"}
            response = await client.get("/api/v1/users/me", headers=headers)
        assert response.status_code == status.HTTP_200_OK
        assert response.json()["email"] == email
        assert response.json()["name"] == "내정보테스터"

    async def test_update_user_me_success(self):
        # 사용자 등록 및 로그인
        email = "update_me@example.com"
        signup_data = {
            "email": email,
            "password": "Password123!",
            "name": "수정전",
            "gender": "M",
            "birth_date": "1990-10-10",
        }
        update_data = {"name": "수정후"}
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            await client.post("/api/v1/auth/signup", json=signup_data)

            login_response = await client.post("/api/v1/auth/login", json={"email": email, "password": "Password123!"})
            access_token = login_response.json()["access_token"]

            # 내 정보 수정
            headers = {"Authorization": f"Bearer {access_token}"}
            response = await client.patch("/api/v1/users/me", json=update_data, headers=headers)
        assert response.status_code == status.HTTP_200_OK
        assert response.json()["name"] == "수정후"

    async def test_get_user_me_unauthorized(self):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            response = await client.get("/api/v1/users/me")
        assert response.status_code == status.HTTP_401_UNAUTHORIZED

    async def test_change_password(self):
        email = "pw_change@example.com"
        old, new = "Password123!", "NewPass456!"
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            await client.post("/api/v1/auth/signup", json={"email": email, "password": old, "name": "비번테스터", "gender": "F", "birth_date": "1992-02-02"})
            token = (await client.post("/api/v1/auth/login", json={"email": email, "password": old})).json()["access_token"]
            url, h = "/api/v1/users/me/password", {"Authorization": f"Bearer {token}"}
            assert (await client.post(url, json={"current_password": old, "password": new})).status_code == 401  # 로그인하지 않음
            assert (await client.post(url, json={"current_password": "Wrong123!", "password": new}, headers=h)).status_code == 400
            assert (await client.post(url, json={"current_password": old, "password": old}, headers=h)).status_code == 400
            assert (await client.post(url, json={"current_password": old, "password": "short"}, headers=h)).status_code == 400
            assert (await client.post(url, json={"current_password": old, "password": new}, headers=h)).status_code == 200
            assert (await client.post("/api/v1/auth/login", json={"email": email, "password": old})).status_code == 400
            assert (await client.post("/api/v1/auth/login", json={"email": email, "password": new})).status_code == 200

    async def test_reset_forgotten_password_with_recovery_code(self):
        """비밀번호를 잊었을 때 복구 번호로 다시 정한다. 번호는 한 번만 쓸 수 있다."""
        email, old, new = "recover@example.com", "Password123!", "NewPass456!"
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            await client.post("/api/v1/auth/signup", json={"email": email, "password": old, "name": "복구테스터", "gender": "F", "birth_date": "1992-02-02"})
            token = (await client.post("/api/v1/auth/login", json={"email": email, "password": old})).json()["access_token"]
            h, show, reset = {"Authorization": f"Bearer {token}"}, "/api/v1/users/me/recovery-code", "/api/v1/auth/password/reset"
            assert (await client.post(show, json={"current_password": old})).status_code == 401
            assert (await client.post(show, json={"current_password": "Wrong123!"}, headers=h)).status_code == 400
            code = (await client.post(show, json={"current_password": old}, headers=h)).json()["recovery_code"]
            assert len(code.replace("-", "")) == 12
            wrong = "0000-0000-0000" if code != "0000-0000-0000" else "1111-1111-1111"
            bad = await client.post(reset, json={"email": email, "recovery_code": wrong, "password": new})
            nobody = await client.post(reset, json={"email": "nobody@example.com", "recovery_code": code, "password": new})
            assert bad.status_code == nobody.status_code == 400 and bad.json() == nobody.json()  # 가입 여부를 알 수 없다
            ok = await client.post(reset, json={"email": email, "recovery_code": code.replace("-", " "), "password": new})
            assert ok.status_code == 200 and ok.json()["recovery_code"] != code
            assert (await client.post(reset, json={"email": email, "recovery_code": code, "password": old})).status_code == 400  # 다시 못 씀
            assert (await client.post("/api/v1/auth/login", json={"email": email, "password": old})).status_code == 400
            assert (await client.post("/api/v1/auth/login", json={"email": email, "password": new})).status_code == 200

    async def test_recovery_code_guessing_is_stopped(self):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            body = {"email": "guess@example.com", "recovery_code": "123456789012", "password": "NewPass456!"}
            codes = [(await client.post("/api/v1/auth/password/reset", json=body)).status_code for _ in range(11)]
        assert codes == [400] * 10 + [429]

    async def test_my_documents_needs_login(self):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            assert (await client.get("/api/v1/documents")).status_code == 401
