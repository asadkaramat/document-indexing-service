"""
E2E tests for the Search Service (http://localhost:8003).

NOTE: Tests that verify actual search results require the indexing worker
to process uploaded documents. These are marked with @pytest.mark.slow
and poll the search endpoint for up to 45 seconds waiting for results.

Run all tests:       pytest tests/e2e/
Run without slow:    pytest tests/e2e/ -m "not slow"
Run only slow:       pytest tests/e2e/ -m slow
"""

import httpx
import pytest

from conftest import (
    SEARCH_URL,
    upload_document,
    wait_for_search_results,
)

_SEARCH_BODY = b"The quick payment terms state that invoices must be paid within 30 days of receipt."
_SEARCH_BODY_2 = b"GDPR Article 17 grants the right to erasure of personal data upon request."


# ---------------------------------------------------------------------------
# POST /search  – input validation
# ---------------------------------------------------------------------------

class TestSearchInputValidation:
    def test_search_requires_auth(self):
        resp = httpx.post(f"{SEARCH_URL}/search", json={"query": "hello"}, timeout=10)
        assert resp.status_code == 401

    def test_search_missing_query_returns_422(self, owner_session):
        resp = httpx.post(
            f"{SEARCH_URL}/search",
            json={"limit": 5},
            headers=owner_session["headers"],
            timeout=10,
        )
        assert resp.status_code == 422

    def test_search_empty_query_returns_200(self, owner_session):
        # Empty string is technically valid input; service handles it gracefully
        resp = httpx.post(
            f"{SEARCH_URL}/search",
            json={"query": "", "limit": 5},
            headers=owner_session["headers"],
            timeout=15,
        )
        assert resp.status_code == 200

    def test_search_response_has_required_fields(self, owner_session):
        resp = httpx.post(
            f"{SEARCH_URL}/search",
            json={"query": "anything"},
            headers=owner_session["headers"],
            timeout=15,
        )
        assert resp.status_code == 200
        data = resp.json()
        assert "results" in data
        assert "query" in data
        assert "took_ms" in data
        assert isinstance(data["results"], list)
        assert isinstance(data["took_ms"], int)

    def test_search_echoes_query_in_response(self, owner_session):
        query = "unique query string for echo test"
        resp = httpx.post(
            f"{SEARCH_URL}/search",
            json={"query": query},
            headers=owner_session["headers"],
            timeout=15,
        )
        assert resp.json()["query"] == query

    def test_search_took_ms_is_non_negative(self, owner_session):
        resp = httpx.post(
            f"{SEARCH_URL}/search",
            json={"query": "latency check"},
            headers=owner_session["headers"],
            timeout=15,
        )
        assert resp.json()["took_ms"] >= 0

    def test_search_no_documents_returns_empty_results(self, owner):
        # Fresh owner tenant with no documents
        resp = httpx.post(
            f"{SEARCH_URL}/search",
            json={"query": "something"},
            headers=owner["headers"],
            timeout=15,
        )
        assert resp.status_code == 200
        assert resp.json()["results"] == []

    def test_search_respects_limit_parameter(self, owner_session):
        resp = httpx.post(
            f"{SEARCH_URL}/search",
            json={"query": "test", "limit": 3},
            headers=owner_session["headers"],
            timeout=15,
        )
        assert resp.status_code == 200
        assert len(resp.json()["results"]) <= 3


# ---------------------------------------------------------------------------
# POST /search  – actual results (requires indexing worker)
# ---------------------------------------------------------------------------

@pytest.mark.slow
class TestSearchResults:
    def test_keyword_query_returns_relevant_document(self, owner):
        """Upload a doc, wait for indexing, verify keyword search finds it."""
        upload_document(owner["headers"], "payment_terms.txt", _SEARCH_BODY)

        result = wait_for_search_results(owner["headers"], "payment terms 30 days")
        assert result is not None, "Search timed out — indexing worker may not be running"
        assert result["results"]

        filenames = [r["filename"] for r in result["results"]]
        assert "payment_terms.txt" in filenames

    def test_semantic_query_returns_related_content(self, owner):
        """
        Semantic search should match conceptually related text even without
        exact keyword overlap. 'invoice due date' should surface content
        about 'payment terms'.
        """
        upload_document(owner["headers"], "invoice_semantics.txt", _SEARCH_BODY)

        result = wait_for_search_results(owner["headers"], "invoice due date")
        assert result is not None, "Search timed out — indexing worker may not be running"
        assert result["results"]

    def test_gdpr_exact_keyword_search(self, owner):
        """Exact keyword match for a technical term like 'GDPR Article 17'."""
        upload_document(owner["headers"], "gdpr_doc.txt", _SEARCH_BODY_2)

        result = wait_for_search_results(owner["headers"], "GDPR Article 17")
        assert result is not None, "Search timed out — indexing worker may not be running"
        filenames = [r["filename"] for r in result["results"]]
        assert "gdpr_doc.txt" in filenames

    def test_result_item_has_required_fields(self, owner):
        """Each result item must contain document_id, chunk_text, filename, score."""
        upload_document(owner["headers"], "field_check.txt", _SEARCH_BODY)

        result = wait_for_search_results(owner["headers"], "payment")
        assert result is not None, "Search timed out — indexing worker may not be running"

        item = result["results"][0]
        assert "document_id" in item
        assert "chunk_text" in item
        assert "filename" in item
        assert "score" in item

    def test_search_result_count_respects_limit(self, owner):
        """With limit=2, at most 2 results are returned even if more are indexed."""
        for i in range(3):
            upload_document(owner["headers"], f"limit_doc_{i}.txt",
                            f"Payment invoice terms number {i}".encode())

        import time
        time.sleep(20)  # wait for all 3 to be indexed

        resp = httpx.post(
            f"{SEARCH_URL}/search",
            json={"query": "payment invoice", "limit": 2},
            headers=owner["headers"],
            timeout=15,
        )
        assert resp.status_code == 200
        assert len(resp.json()["results"]) <= 2
