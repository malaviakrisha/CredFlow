"""Integration tests for Authentication API and Security modules."""

import uuid
import pytest
from fastapi.testclient import TestClient
from app.main import app
from app.core.security import hash_password, verify_password, create_session_token, verify_session_token
from app.api.deps import enforce_ownership
from app.models.user import User
from fastapi import HTTPException


@pytest.fixture
def client():
    return TestClient(app)


def test_health_check(client):
    response = client.get("/health")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "healthy"
    assert data["app"] == "CredFlow"


def test_argon2id_security():
    password = "SuperSecretPassword123!"
    hashed = hash_password(password)

    assert hashed != password
    assert hashed.startswith("$argon2id$")
    assert verify_password(password, hashed) is True
    assert verify_password("WrongPassword123!", hashed) is False


def test_session_token_cryptography():
    user_id = uuid.uuid4()
    token = create_session_token(user_id)

    # Valid token verification
    verified_id = verify_session_token(token)
    assert verified_id == user_id

    # Tampered token verification must fail
    tampered_token = token[:-4] + "abcd"
    assert verify_session_token(tampered_token) is None

    # Garbage token verification must fail
    assert verify_session_token("invalid.token.string") is None
    assert verify_session_token("") is None


def test_enforce_ownership_check():
    user_a_id = uuid.uuid4()
    user_b_id = uuid.uuid4()

    mock_user = User(
        id=user_a_id,
        email="user_a@example.com",
        password_hash="hash",
        full_name="User A",
    )

    # Same user should not raise
    enforce_ownership(user_a_id, mock_user)

    # Different user must raise 403 Forbidden
    with pytest.raises(HTTPException) as exc_info:
        enforce_ownership(user_b_id, mock_user)
    assert exc_info.value.status_code == 403
    assert "Access forbidden" in exc_info.value.detail


def test_auth_full_journey(client):
    # Unique email for every test run
    unique_suffix = uuid.uuid4().hex[:8]
    test_email = f"freelancer_{unique_suffix}@credflow.dev"
    test_password = "SecurePassword2026!"

    # 1. Register
    reg_payload = {
        "email": test_email,
        "password": test_password,
        "full_name": "Test Freelancer",
        "default_currency": "inr",
    }
    reg_res = client.post("/api/v1/auth/register", json=reg_payload)
    assert reg_res.status_code == 201, reg_res.text
    reg_data = reg_res.json()
    assert reg_data["user"]["email"] == test_email
    assert reg_data["user"]["default_currency"] == "INR"
    assert "credflow_session" in reg_res.cookies

    # 2. Get current user profile (/me) using session cookie
    me_res = client.get("/api/v1/auth/me")
    assert me_res.status_code == 200, me_res.text
    me_data = me_res.json()
    assert me_data["email"] == test_email
    assert me_data["full_name"] == "Test Freelancer"

    # 3. Duplicate registration should return 409 Conflict
    dup_res = client.post("/api/v1/auth/register", json=reg_payload)
    assert dup_res.status_code == 409

    # 4. Logout
    logout_res = client.post("/api/v1/auth/logout")
    assert logout_res.status_code == 200
    assert logout_res.json()["success"] is True

    # 5. Access /me after logout without cookie should return 401
    unauth_client = TestClient(app)
    unauth_res = unauth_client.get("/api/v1/auth/me")
    assert unauth_res.status_code == 401

    # 6. Login with correct credentials
    login_payload = {
        "email": test_email,
        "password": test_password,
    }
    login_res = client.post("/api/v1/auth/login", json=login_payload)
    assert login_res.status_code == 200
    assert "credflow_session" in login_res.cookies

    # 7. Login with invalid password returns 401
    bad_login_res = client.post(
        "/api/v1/auth/login",
        json={"email": test_email, "password": "WrongPassword!"},
    )
    assert bad_login_res.status_code == 401

