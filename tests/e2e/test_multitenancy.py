"""
E2E tests for multi-tenant isolation.

Verifies that users in one tenant cannot access, discover, or affect
resources belonging to a different tenant.

Covers:
  - Document list isolation
  - Document get isolation
  - Document delete isolation
  - Search result isolation
  - Tenant user list isolation
"""

import httpx
import pytest

from conftest import (
    AUTH_URL,
    DOC_URL,
    SEARCH_URL,
    upload_document,
    wait_for_search_results,
)

_CONTENT_A = b"Confidential data belonging exclusively to Tenant A."
_CONTENT_B = b"Proprietary information owned solely by Tenant B."


# ---------------------------------------------------------------------------
# Document isolation
# ---------------------------------------------------------------------------

class TestDocumentIsolation:
    def test_tenant_a_cannot_see_tenant_b_documents(self, owner, second_owner):
        upload_document(second_owner["headers"], "tenant_b_secret.txt", _CONTENT_B)

        resp = httpx.get(f"{DOC_URL}/documents", headers=owner["headers"], timeout=10)
        assert resp.status_code == 200
        filenames = [d["filename"] for d in resp.json()]
        assert "tenant_b_secret.txt" not in filenames

    def test_tenant_b_cannot_see_tenant_a_documents(self, owner, second_owner):
        upload_document(owner["headers"], "tenant_a_secret.txt", _CONTENT_A)

        resp = httpx.get(f"{DOC_URL}/documents", headers=second_owner["headers"], timeout=10)
        assert resp.status_code == 200
        filenames = [d["filename"] for d in resp.json()]
        assert "tenant_a_secret.txt" not in filenames

    def test_cross_tenant_get_by_id_returns_404(self, owner, second_owner):
        upload_resp = upload_document(owner["headers"], "cross_get.txt", _CONTENT_A)
        doc_id = upload_resp.json()["document_id"]

        # Tenant B tries to fetch Tenant A's document by ID
        resp = httpx.get(
            f"{DOC_URL}/documents/{doc_id}",
            headers=second_owner["headers"],
            timeout=10,
        )
        assert resp.status_code == 404

    def test_cross_tenant_delete_returns_404(self, owner, second_owner):
        upload_resp = upload_document(owner["headers"], "cross_delete.txt", _CONTENT_A)
        doc_id = upload_resp.json()["document_id"]

        # Tenant B (owner role in their own tenant) tries to delete Tenant A's doc
        resp = httpx.delete(
            f"{DOC_URL}/documents/{doc_id}",
            headers=second_owner["headers"],
            timeout=10,
        )
        assert resp.status_code == 404

        # Verify doc still exists for Tenant A
        get_resp = httpx.get(
            f"{DOC_URL}/documents/{doc_id}",
            headers=owner["headers"],
            timeout=10,
        )
        assert get_resp.status_code == 200

    def test_tenants_have_independent_document_counts(self, owner, second_owner):
        upload_document(owner["headers"], "a_only.txt", _CONTENT_A)

        list_b = httpx.get(f"{DOC_URL}/documents", headers=second_owner["headers"], timeout=10)
        count_b = len(list_b.json())

        list_a = httpx.get(f"{DOC_URL}/documents", headers=owner["headers"], timeout=10)
        count_a = len(list_a.json())

        # Tenant A uploaded one doc; Tenant B should not see it
        assert count_a >= 1
        # Tenant B's count is unaffected by Tenant A's upload
        filenames_b = [d["filename"] for d in list_b.json()]
        assert "a_only.txt" not in filenames_b


# ---------------------------------------------------------------------------
# Search isolation
# ---------------------------------------------------------------------------

@pytest.mark.slow
class TestSearchIsolation:
    def test_search_does_not_return_other_tenant_results(self, owner, second_owner):
        """
        Both tenants upload uniquely-worded documents. Neither tenant's
        search should surface the other's content.
        """
        unique_term_a = "xylophone7734tenantA"
        unique_term_b = "zygote9921tenantB"

        upload_document(
            owner["headers"], "tenant_a_unique.txt",
            f"This document contains {unique_term_a} which is unique to tenant A.".encode(),
        )
        upload_document(
            second_owner["headers"], "tenant_b_unique.txt",
            f"This document contains {unique_term_b} which is unique to tenant B.".encode(),
        )

        # Tenant A searches for its own term
        result_a = wait_for_search_results(owner["headers"], unique_term_a, max_wait=45)
        if result_a:
            for r in result_a["results"]:
                assert unique_term_b not in r.get("chunk_text", ""), (
                    "Tenant A's search results contained Tenant B's content"
                )

        # Tenant B searches for its own term
        result_b = wait_for_search_results(second_owner["headers"], unique_term_b, max_wait=45)
        if result_b:
            for r in result_b["results"]:
                assert unique_term_a not in r.get("chunk_text", ""), (
                    "Tenant B's search results contained Tenant A's content"
                )

    def test_searching_for_other_tenants_unique_term_returns_empty(self, owner, second_owner):
        """Tenant A cannot find Tenant B's documents by searching for their unique content."""
        unique_term_b = "secretphrase_onlytenantb_9182"
        upload_document(
            second_owner["headers"], "tb_exclusive.txt",
            f"Tenant B exclusive: {unique_term_b}".encode(),
        )

        import time
        time.sleep(15)  # let indexing finish for Tenant B

        # Tenant A searches for Tenant B's unique term — should find nothing
        resp = httpx.post(
            f"{SEARCH_URL}/search",
            json={"query": unique_term_b},
            headers=owner["headers"],
            timeout=15,
        )
        assert resp.status_code == 200
        assert resp.json()["results"] == [], (
            "Tenant A's search returned results from Tenant B's index"
        )


# ---------------------------------------------------------------------------
# User management isolation
# ---------------------------------------------------------------------------

class TestUserManagementIsolation:
    def test_cannot_list_users_of_another_tenant(self, owner, second_owner):
        other_tenant_id = second_owner["user"]["tenant_id"]
        resp = httpx.get(
            f"{AUTH_URL}/tenants/{other_tenant_id}/users",
            headers=owner["headers"],
            timeout=10,
        )
        assert resp.status_code == 403

    def test_cannot_update_role_of_user_in_another_tenant(self, owner, second_owner):
        other_user_id = second_owner["user"]["user_id"]
        resp = httpx.put(
            f"{AUTH_URL}/users/{other_user_id}/role",
            json={"role": "reader"},
            headers=owner["headers"],
            timeout=10,
        )
        assert resp.status_code == 403
