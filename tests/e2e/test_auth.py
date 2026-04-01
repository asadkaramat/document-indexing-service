"""
E2E tests for the Auth Service (http://localhost:8001).

Covers:
  - POST /auth/login  (dev login / registration)
  - GET  /auth/me     (current user info)
  - JWT authentication enforcement across services
"""

import httpx
import pytest

from conftest import AUTH_URL, DOC_URL, SEARCH_URL, auth_headers, login, unique_email


# ---------------------------------------------------------------------------
# POST /auth/login
# ---------------------------------------------------------------------------

class TestDevLogin:
    def test_new_user_gets_owner_role(self):
        _, user = login(unique_email())
        assert user["role"] == "owner"

    def test_new_user_response_has_required_fields(self):
        token, user = login(unique_email())
        assert token
        assert user["user_id"]
        assert user["tenant_id"]
        assert user["email"]
        assert user["role"]

    def test_same_email_returns_same_account(self):
        email = unique_email()
        _, user1 = login(email)
        _, user2 = login(email)
        assert user1["user_id"] == user2["user_id"]
        assert user1["tenant_id"] == user2["tenant_id"]

    def test_different_emails_get_different_tenants(self):
        _, user_a = login(unique_email("domain-a.com"))
        _, user_b = login(unique_email("domain-b.com"))
        assert user_a["tenant_id"] != user_b["tenant_id"]

    def test_login_missing_at_sign_returns_400(self):
        resp = httpx.post(f"{AUTH_URL}/auth/login", json={"email": "notanemail"})
        assert resp.status_code == 400

    def test_login_empty_email_returns_400(self):
        resp = httpx.post(f"{AUTH_URL}/auth/login", json={"email": ""})
        assert resp.status_code == 400

    def test_login_missing_body_returns_422(self):
        resp = httpx.post(f"{AUTH_URL}/auth/login", json={})
        assert resp.status_code == 422

    def test_login_email_is_lowercased(self):
        base = unique_email()
        upper_email = base.upper()
        lower_email = base.lower()
        _, user1 = login(upper_email)
        _, user2 = login(lower_email)
        assert user1["user_id"] == user2["user_id"]


# ---------------------------------------------------------------------------
# GET /auth/me
# ---------------------------------------------------------------------------

class TestGetMe:
    def test_returns_current_user_info(self, owner_session):
        resp = httpx.get(f"{AUTH_URL}/auth/me", headers=owner_session["headers"])
        assert resp.status_code == 200
        data = resp.json()
        assert data["user_id"] == owner_session["user"]["user_id"]
        assert data["tenant_id"] == owner_session["user"]["tenant_id"]
        assert data["email"] == owner_session["email"]
        assert data["role"] == "owner"

    def test_no_token_returns_401(self):
        resp = httpx.get(f"{AUTH_URL}/auth/me")
        assert resp.status_code == 401

    def test_invalid_token_returns_401(self):
        resp = httpx.get(
            f"{AUTH_URL}/auth/me",
            headers={"Authorization": "Bearer this.is.not.a.valid.token"},
        )
        assert resp.status_code == 401

    def test_malformed_authorization_header_returns_401(self):
        resp = httpx.get(
            f"{AUTH_URL}/auth/me",
            headers={"Authorization": "NotBearer sometoken"},
        )
        assert resp.status_code == 401


# ---------------------------------------------------------------------------
# JWT enforcement across services
# ---------------------------------------------------------------------------

class TestJWTEnforcement:
    """Verify that every protected service rejects requests without a valid JWT."""

    def test_document_service_upload_requires_auth(self):
        resp = httpx.post(
            f"{DOC_URL}/documents",
            files={"file": ("test.txt", b"hello", "text/plain")},
        )
        assert resp.status_code == 401

    def test_document_service_list_requires_auth(self):
        resp = httpx.get(f"{DOC_URL}/documents")
        assert resp.status_code == 401

    def test_search_service_requires_auth(self):
        resp = httpx.post(f"{SEARCH_URL}/search", json={"query": "hello"})
        assert resp.status_code == 401
