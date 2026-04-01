"""
Shared fixtures and helpers for the end-to-end test suite.

Requires the full Docker Compose stack to be running:
    docker-compose up -d

Services expected at:
    Auth Service     -> http://localhost:8001
    Document Service -> http://localhost:8002
    Search Service   -> http://localhost:8003
"""

import io
import time
import uuid

import httpx
import pytest

AUTH_URL = "http://localhost:8001"
DOC_URL = "http://localhost:8002"
SEARCH_URL = "http://localhost:8003"

# ---------------------------------------------------------------------------
# Helper functions (stateless, usable outside fixtures)
# ---------------------------------------------------------------------------

def unique_email(domain: str = "e2etest.com") -> str:
    """Generate a unique email address to avoid cross-test state pollution."""
    return f"test-{uuid.uuid4().hex[:10]}@{domain}"


def login(email: str) -> tuple[str, dict]:
    """Log in (or register) via the dev login endpoint. Returns (token, user)."""
    resp = httpx.post(f"{AUTH_URL}/auth/login", json={"email": email}, timeout=10)
    resp.raise_for_status()
    data = resp.json()
    return data["access_token"], data["user"]


def auth_headers(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


def make_txt_file(content: str = "Hello world, this is a test document.") -> tuple[str, bytes, str]:
    """Return (filename, file_bytes, content_type) for a .txt upload."""
    return "test.txt", content.encode(), "text/plain"


def make_large_file(size_mb: int = 11) -> tuple[str, bytes, str]:
    """Return a file exceeding the 10MB limit."""
    return "large.txt", b"x" * (size_mb * 1024 * 1024), "text/plain"


def upload_document(headers: dict, filename: str, file_bytes: bytes,
                    content_type: str = "text/plain") -> httpx.Response:
    return httpx.post(
        f"{DOC_URL}/documents",
        files={"file": (filename, io.BytesIO(file_bytes), content_type)},
        headers=headers,
        timeout=30,
    )


def wait_for_search_results(headers: dict, query: str,
                             max_wait: int = 45, poll_interval: int = 3) -> dict | None:
    """
    Poll the search endpoint until at least one result appears or max_wait seconds pass.
    Returns the full response JSON on success, None on timeout.
    """
    deadline = time.time() + max_wait
    while time.time() < deadline:
        resp = httpx.post(
            f"{SEARCH_URL}/search",
            json={"query": query, "limit": 5},
            headers=headers,
            timeout=15,
        )
        if resp.status_code == 200 and resp.json().get("results"):
            return resp.json()
        time.sleep(poll_interval)
    return None


# ---------------------------------------------------------------------------
# Session-scoped fixtures (created once per test session for speed)
# ---------------------------------------------------------------------------

@pytest.fixture(scope="session")
def owner_session():
    """An owner user used across tests that only need read access."""
    email = unique_email()
    token, user = login(email)
    return {
        "token": token,
        "user": user,
        "email": email,
        "headers": auth_headers(token),
    }


# ---------------------------------------------------------------------------
# Function-scoped fixtures (fresh per test to ensure isolation)
# ---------------------------------------------------------------------------

@pytest.fixture
def owner():
    """A fresh owner user for tests that mutate state."""
    email = unique_email()
    token, user = login(email)
    return {
        "token": token,
        "user": user,
        "email": email,
        "headers": auth_headers(token),
    }


@pytest.fixture
def second_owner():
    """A second independent owner in a different tenant."""
    email = unique_email("other-tenant.com")
    token, user = login(email)
    return {
        "token": token,
        "user": user,
        "email": email,
        "headers": auth_headers(token),
    }


@pytest.fixture
def reader(owner):
    """
    A reader user that belongs to the same tenant as `owner`.
    Created by logging in with a new email, then having the owner
    demote them to reader role.
    """
    reader_email = unique_email(owner["email"].split("@")[1])
    reader_token, reader_user = login(reader_email)

    # Owner demotes the new user to reader
    resp = httpx.put(
        f"{AUTH_URL}/users/{reader_user['user_id']}/role",
        json={"role": "reader"},
        headers=owner["headers"],
        timeout=10,
    )
    resp.raise_for_status()

    # Re-login so the JWT reflects the updated role
    reader_token2, reader_user2 = login(reader_email)
    return {
        "token": reader_token2,
        "user": reader_user2,
        "email": reader_email,
        "headers": auth_headers(reader_token2),
    }
