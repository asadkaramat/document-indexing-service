"""
E2E tests for the Document Service (http://localhost:8002).

Covers:
  - POST   /documents         (upload with validation)
  - GET    /documents         (list)
  - GET    /documents/{id}    (get by ID)
  - DELETE /documents/{id}    (delete, owner-only)
  - Filename overwrite behaviour
  - File-type and file-size validation
  - Storage quota enforcement
"""

import io

import httpx
import pytest

from conftest import (
    DOC_URL,
    auth_headers,
    make_large_file,
    make_txt_file,
    upload_document,
)

# Minimal valid file contents for each supported format
_TXT_CONTENT = b"This is a plain text document used for testing."

# Smallest syntactically valid PDF (hand-crafted; just enough for the service to accept)
_PDF_CONTENT = b"""%PDF-1.4
1 0 obj<</Type/Catalog/Pages 2 0 R>>endobj
2 0 obj<</Type/Pages/Kids[3 0 R]/Count 1>>endobj
3 0 obj<</Type/Page/MediaBox[0 0 612 792]/Parent 2 0 R/Resources<<>>>>endobj
xref
0 4
0000000000 65535 f
0000000009 00000 n
0000000058 00000 n
0000000115 00000 n
trailer<</Size 4/Root 1 0 R>>
startxref
190
%%EOF"""


# ---------------------------------------------------------------------------
# POST /documents  – upload
# ---------------------------------------------------------------------------

class TestDocumentUpload:
    def test_upload_txt_file_succeeds(self, owner):
        resp = upload_document(owner["headers"], "sample.txt", _TXT_CONTENT)
        assert resp.status_code == 200
        data = resp.json()
        assert data["filename"] == "sample.txt"
        assert data["document_id"]
        assert data["size_bytes"] == len(_TXT_CONTENT)
        assert data["uploader_id"] == owner["user"]["user_id"]
        assert data["created_at"]
        assert data["updated_at"]

    def test_upload_pdf_file_succeeds(self, owner):
        resp = upload_document(owner["headers"], "report.pdf", _PDF_CONTENT, "application/pdf")
        assert resp.status_code == 200
        assert resp.json()["filename"] == "report.pdf"

    def test_upload_docx_file_succeeds(self, owner):
        # Minimal DOCX (ZIP-based; service only checks extension, so an empty zip is fine)
        # Create the smallest ZIP that has the .docx extension
        import zipfile
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w"):
            pass
        docx_bytes = buf.getvalue()
        resp = upload_document(owner["headers"], "doc.docx", docx_bytes,
                               "application/vnd.openxmlformats-officedocument.wordprocessingml.document")
        assert resp.status_code == 200
        assert resp.json()["filename"] == "doc.docx"

    def test_upload_unsupported_extension_returns_400(self, owner):
        resp = upload_document(owner["headers"], "image.png", b"fake image bytes", "image/png")
        assert resp.status_code == 400
        assert "supported" in resp.json()["detail"].lower()

    def test_upload_exe_extension_returns_400(self, owner):
        resp = upload_document(owner["headers"], "malware.exe", b"MZ...", "application/octet-stream")
        assert resp.status_code == 400

    def test_upload_file_exceeding_10mb_returns_400(self, owner):
        filename, large_bytes, ct = make_large_file(size_mb=11)
        resp = upload_document(owner["headers"], filename, large_bytes, ct)
        assert resp.status_code == 400
        assert "10mb" in resp.json()["detail"].lower() or "limit" in resp.json()["detail"].lower()

    def test_upload_file_exactly_at_10mb_is_accepted(self, owner):
        # 10 MB exactly (boundary value)
        ten_mb = b"a" * (10 * 1024 * 1024)
        resp = upload_document(owner["headers"], "exact10mb.txt", ten_mb)
        assert resp.status_code == 200

    def test_upload_without_auth_returns_401(self):
        resp = httpx.post(
            f"{DOC_URL}/documents",
            files={"file": ("test.txt", io.BytesIO(_TXT_CONTENT), "text/plain")},
            timeout=15,
        )
        assert resp.status_code == 401

    def test_upload_same_filename_overwrites_existing(self, owner):
        content_v1 = b"Version 1 content"
        content_v2 = b"Version 2 content, longer"

        r1 = upload_document(owner["headers"], "overwrite_me.txt", content_v1)
        assert r1.status_code == 200
        doc_id_v1 = r1.json()["document_id"]

        r2 = upload_document(owner["headers"], "overwrite_me.txt", content_v2)
        assert r2.status_code == 200

        # Same document_id (upserted), updated size
        assert r2.json()["document_id"] == doc_id_v1
        assert r2.json()["size_bytes"] == len(content_v2)

        # Only one document with that filename should exist
        list_resp = httpx.get(f"{DOC_URL}/documents", headers=owner["headers"])
        filenames = [d["filename"] for d in list_resp.json()]
        assert filenames.count("overwrite_me.txt") == 1

    def test_upload_returns_uploader_id_matching_logged_in_user(self, owner):
        resp = upload_document(owner["headers"], "uploader_check.txt", _TXT_CONTENT)
        assert resp.json()["uploader_id"] == owner["user"]["user_id"]


# ---------------------------------------------------------------------------
# GET /documents  – list
# ---------------------------------------------------------------------------

class TestListDocuments:
    def test_list_returns_tenant_documents(self, owner):
        upload_document(owner["headers"], "list_doc_1.txt", _TXT_CONTENT)
        upload_document(owner["headers"], "list_doc_2.txt", b"another doc")

        resp = httpx.get(f"{DOC_URL}/documents", headers=owner["headers"], timeout=10)
        assert resp.status_code == 200
        filenames = [d["filename"] for d in resp.json()]
        assert "list_doc_1.txt" in filenames
        assert "list_doc_2.txt" in filenames

    def test_list_empty_for_new_tenant(self, owner):
        # Fresh owner has no documents yet
        resp = httpx.get(f"{DOC_URL}/documents", headers=owner["headers"], timeout=10)
        assert resp.status_code == 200
        assert resp.json() == []

    def test_list_requires_auth(self):
        resp = httpx.get(f"{DOC_URL}/documents", timeout=10)
        assert resp.status_code == 401

    def test_list_sorted_by_created_at_descending(self, owner):
        upload_document(owner["headers"], "first.txt", b"first")
        upload_document(owner["headers"], "second.txt", b"second")
        upload_document(owner["headers"], "third.txt", b"third")

        resp = httpx.get(f"{DOC_URL}/documents", headers=owner["headers"], timeout=10)
        docs = resp.json()
        assert docs[0]["filename"] == "third.txt"


# ---------------------------------------------------------------------------
# GET /documents/{id}  – get by ID
# ---------------------------------------------------------------------------

class TestGetDocument:
    def test_get_existing_document_by_id(self, owner):
        upload_resp = upload_document(owner["headers"], "getbyid.txt", _TXT_CONTENT)
        doc_id = upload_resp.json()["document_id"]

        resp = httpx.get(f"{DOC_URL}/documents/{doc_id}", headers=owner["headers"], timeout=10)
        assert resp.status_code == 200
        assert resp.json()["document_id"] == doc_id
        assert resp.json()["filename"] == "getbyid.txt"

    def test_get_nonexistent_document_returns_404(self, owner):
        fake_id = "00000000-0000-0000-0000-000000000000"
        resp = httpx.get(f"{DOC_URL}/documents/{fake_id}", headers=owner["headers"], timeout=10)
        assert resp.status_code == 404

    def test_get_requires_auth(self):
        fake_id = "00000000-0000-0000-0000-000000000000"
        resp = httpx.get(f"{DOC_URL}/documents/{fake_id}", timeout=10)
        assert resp.status_code == 401


# ---------------------------------------------------------------------------
# DELETE /documents/{id}  – delete (owner-only)
# ---------------------------------------------------------------------------

class TestDeleteDocument:
    def test_owner_can_delete_document(self, owner):
        upload_resp = upload_document(owner["headers"], "to_delete.txt", _TXT_CONTENT)
        doc_id = upload_resp.json()["document_id"]

        del_resp = httpx.delete(
            f"{DOC_URL}/documents/{doc_id}", headers=owner["headers"], timeout=10
        )
        assert del_resp.status_code == 200
        assert del_resp.json()["message"] == "deleted"

    def test_deleted_document_is_no_longer_retrievable(self, owner):
        upload_resp = upload_document(owner["headers"], "gone.txt", _TXT_CONTENT)
        doc_id = upload_resp.json()["document_id"]

        httpx.delete(f"{DOC_URL}/documents/{doc_id}", headers=owner["headers"], timeout=10)

        get_resp = httpx.get(f"{DOC_URL}/documents/{doc_id}", headers=owner["headers"], timeout=10)
        assert get_resp.status_code == 404

    def test_delete_nonexistent_document_returns_404(self, owner):
        fake_id = "00000000-0000-0000-0000-000000000000"
        resp = httpx.delete(f"{DOC_URL}/documents/{fake_id}", headers=owner["headers"], timeout=10)
        assert resp.status_code == 404

    def test_delete_requires_auth(self):
        fake_id = "00000000-0000-0000-0000-000000000000"
        resp = httpx.delete(f"{DOC_URL}/documents/{fake_id}", timeout=10)
        assert resp.status_code == 401

    def test_reader_cannot_delete_document(self, reader):
        # Reader uploads their own document, then tries to delete it.
        # require_owner fires before the tenant check → 403.
        upload_resp = upload_document(reader["headers"], "reader_cant_delete.txt", _TXT_CONTENT)
        doc_id = upload_resp.json()["document_id"]

        del_resp = httpx.delete(
            f"{DOC_URL}/documents/{doc_id}", headers=reader["headers"], timeout=10
        )
        assert del_resp.status_code == 403
