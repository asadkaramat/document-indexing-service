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
import os
import time
import uuid

import httpx
import pytest

# When running inside Docker the test-runner service sets these env vars to
# the internal service hostnames. Locally they fall back to localhost.
AUTH_URL = os.getenv("AUTH_URL", "http://localhost:18001")
DOC_URL = os.getenv("DOC_URL", "http://localhost:18002")
SEARCH_URL = os.getenv("SEARCH_URL", "http://localhost:18003")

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
def reader():
    """
    A reader user in their own tenant. Created by logging in (gets owner
    role), self-demoting to reader via the role API, then re-logging in to
    get an updated JWT.

    Note: the dev-login flow creates a new tenant per email, so a reader
    cannot be placed in the same tenant as another owner via the API.
    Role restriction tests therefore operate on the reader's own resources.
    """
    email = unique_email("reader.com")
    token, user = login(email)

    # Self-demote from owner → reader while the JWT still has owner role
    resp = httpx.put(
        f"{AUTH_URL}/users/{user['user_id']}/role",
        json={"role": "reader"},
        headers=auth_headers(token),
        timeout=10,
    )
    resp.raise_for_status()

    # Re-login to get a fresh JWT that reflects role=reader
    token2, user2 = login(email)
    return {
        "token": token2,
        "user": user2,
        "email": email,
        "headers": auth_headers(token2),
    }
