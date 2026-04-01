"""
E2E tests for Role-Based Access Control (RBAC).

Roles:
  owner  — upload, search, delete, manage users
  reader — upload, search only (no delete, no role management)

Covers:
  - Owner permissions (all operations succeed)
  - Reader permissions (upload/search succeed; delete/manage-users fail with 403)
  - PUT /users/{id}/role  (owner-only; role validation)
  - GET /tenants/{id}/users  (any authenticated user of that tenant)
"""

import httpx
import pytest

from conftest import AUTH_URL, DOC_URL, upload_document

_CONTENT = b"RBAC test document content."


# ---------------------------------------------------------------------------
# Owner capabilities
# ---------------------------------------------------------------------------

class TestOwnerPermissions:
    def test_owner_can_upload(self, owner):
        resp = upload_document(owner["headers"], "owner_upload.txt", _CONTENT)
        assert resp.status_code == 200

    def test_owner_can_list_documents(self, owner):
        resp = httpx.get(f"{DOC_URL}/documents", headers=owner["headers"], timeout=10)
        assert resp.status_code == 200

    def test_owner_can_delete_document(self, owner):
        upload_resp = upload_document(owner["headers"], "owner_delete.txt", _CONTENT)
        doc_id = upload_resp.json()["document_id"]

        del_resp = httpx.delete(
            f"{DOC_URL}/documents/{doc_id}", headers=owner["headers"], timeout=10
        )
        assert del_resp.status_code == 200

    def test_owner_can_list_tenant_users(self, owner):
        tenant_id = owner["user"]["tenant_id"]
        resp = httpx.get(
            f"{AUTH_URL}/tenants/{tenant_id}/users",
            headers=owner["headers"],
            timeout=10,
        )
        assert resp.status_code == 200
        assert isinstance(resp.json(), list)

    def test_owner_can_update_user_role(self, owner, reader):
        user_id = reader["user"]["user_id"]
        resp = httpx.put(
            f"{AUTH_URL}/users/{user_id}/role",
            json={"role": "owner"},
            headers=owner["headers"],
            timeout=10,
        )
        assert resp.status_code == 200
        assert resp.json()["role"] == "owner"

    def test_owner_can_promote_reader_to_owner(self, owner, reader):
        user_id = reader["user"]["user_id"]
        resp = httpx.put(
            f"{AUTH_URL}/users/{user_id}/role",
            json={"role": "owner"},
            headers=owner["headers"],
            timeout=10,
        )
        assert resp.status_code == 200

    def test_owner_can_demote_back_to_reader(self, owner, reader):
        user_id = reader["user"]["user_id"]
        resp = httpx.put(
            f"{AUTH_URL}/users/{user_id}/role",
            json={"role": "reader"},
            headers=owner["headers"],
            timeout=10,
        )
        assert resp.status_code == 200
        assert resp.json()["role"] == "reader"


# ---------------------------------------------------------------------------
# Reader capabilities
# ---------------------------------------------------------------------------

class TestReaderPermissions:
    def test_reader_can_upload(self, reader):
        resp = upload_document(reader["headers"], "reader_upload.txt", _CONTENT)
        assert resp.status_code == 200

    def test_reader_can_list_documents(self, reader):
        resp = httpx.get(f"{DOC_URL}/documents", headers=reader["headers"], timeout=10)
        assert resp.status_code == 200

    def test_reader_can_get_document_by_id(self, owner, reader):
        upload_resp = upload_document(owner["headers"], "reader_get.txt", _CONTENT)
        doc_id = upload_resp.json()["document_id"]

        resp = httpx.get(
            f"{DOC_URL}/documents/{doc_id}", headers=reader["headers"], timeout=10
        )
        assert resp.status_code == 200

    def test_reader_cannot_delete_document(self, owner, reader):
        upload_resp = upload_document(owner["headers"], "no_delete_by_reader.txt", _CONTENT)
        doc_id = upload_resp.json()["document_id"]

        resp = httpx.delete(
            f"{DOC_URL}/documents/{doc_id}", headers=reader["headers"], timeout=10
        )
        assert resp.status_code == 403

    def test_reader_cannot_update_user_roles(self, owner, reader):
        owner_id = owner["user"]["user_id"]
        resp = httpx.put(
            f"{AUTH_URL}/users/{owner_id}/role",
            json={"role": "reader"},
            headers=reader["headers"],
            timeout=10,
        )
        assert resp.status_code == 403

    def test_reader_cannot_demote_themselves(self, reader):
        """A reader cannot change their own role even to the same role."""
        resp = httpx.put(
            f"{AUTH_URL}/users/{reader['user']['user_id']}/role",
            json={"role": "owner"},
            headers=reader["headers"],
            timeout=10,
        )
        assert resp.status_code == 403


# ---------------------------------------------------------------------------
# Role validation
# ---------------------------------------------------------------------------

class TestRoleValidation:
    def test_update_role_to_invalid_value_returns_400(self, owner, reader):
        user_id = reader["user"]["user_id"]
        resp = httpx.put(
            f"{AUTH_URL}/users/{user_id}/role",
            json={"role": "superadmin"},
            headers=owner["headers"],
            timeout=10,
        )
        assert resp.status_code == 400

    def test_update_role_missing_body_returns_422(self, owner, reader):
        user_id = reader["user"]["user_id"]
        resp = httpx.put(
            f"{AUTH_URL}/users/{user_id}/role",
            json={},
            headers=owner["headers"],
            timeout=10,
        )
        assert resp.status_code == 422

    def test_update_role_nonexistent_user_returns_404(self, owner):
        fake_id = "00000000-0000-0000-0000-000000000000"
        resp = httpx.put(
            f"{AUTH_URL}/users/{fake_id}/role",
            json={"role": "reader"},
            headers=owner["headers"],
            timeout=10,
        )
        assert resp.status_code == 404


# ---------------------------------------------------------------------------
# Tenant user listing
# ---------------------------------------------------------------------------

class TestTenantUserListing:
    def test_list_users_returns_correct_tenant_members(self, owner, reader):
        tenant_id = owner["user"]["tenant_id"]
        resp = httpx.get(
            f"{AUTH_URL}/tenants/{tenant_id}/users",
            headers=owner["headers"],
            timeout=10,
        )
        assert resp.status_code == 200
        users = resp.json()
        user_ids = [u["user_id"] for u in users]
        # Both owner and reader should appear
        assert owner["user"]["user_id"] in user_ids
        assert reader["user"]["user_id"] in user_ids

    def test_list_users_response_has_required_fields(self, owner):
        tenant_id = owner["user"]["tenant_id"]
        resp = httpx.get(
            f"{AUTH_URL}/tenants/{tenant_id}/users",
            headers=owner["headers"],
            timeout=10,
        )
        for user in resp.json():
            assert "user_id" in user
            assert "email" in user
            assert "role" in user
            assert "created_at" in user

    def test_reader_can_list_their_own_tenant_users(self, owner, reader):
        """Any authenticated user (including reader) can see their own tenant's members."""
        tenant_id = reader["user"]["tenant_id"]
        resp = httpx.get(
            f"{AUTH_URL}/tenants/{tenant_id}/users",
            headers=reader["headers"],
            timeout=10,
        )
        assert resp.status_code == 200
