import uuid
from fastapi import APIRouter, HTTPException, Depends, UploadFile, File
from app.models import DocumentResponse
from app.dependencies import get_current_user, require_owner
from app.database import get_pool
from app.config import settings
from app.services.encryption_service import encryption_service
from app.services.storage_service import upload_object, delete_object
from app.services.queue_service import push_indexing_job
from app.services.audit_service import write_audit_log
from app.services.search_service import delete_document_chunks

router = APIRouter(prefix="/documents", tags=["documents"])


@router.post("", response_model=DocumentResponse)
async def upload_document(
    file: UploadFile = File(...),
    current_user: dict = Depends(get_current_user),
):
    allowed_extensions = (".txt", ".pdf", ".docx")
    if not file.filename.lower().endswith(allowed_extensions):
        raise HTTPException(status_code=400, detail="Only .txt, .pdf, and .docx files are supported")

    file_bytes = await file.read()

    if len(file_bytes) > settings.max_file_size_bytes:
        raise HTTPException(status_code=400, detail=f"File exceeds 10MB limit")

    pool = await get_pool()
    tenant_id = current_user["tenant_id"]
    user_id = current_user["user_id"]

    # Check tenant storage quota
    async with pool.acquire() as conn:
        total = await conn.fetchval(
            "SELECT COALESCE(SUM(size_bytes), 0) FROM documents WHERE tenant_id = $1::uuid",
            tenant_id
        )
        if total + len(file_bytes) > settings.max_tenant_storage_bytes:
            raise HTTPException(status_code=400, detail="Tenant storage quota exceeded (1GB)")

        # Fetch encryption key
        key_row = await conn.fetchrow(
            "SELECT fernet_key FROM encryption_keys WHERE tenant_id = $1::uuid",
            tenant_id
        )
        if not key_row:
            raise HTTPException(status_code=500, detail="Encryption key not found for tenant")

        fernet_key = key_row["fernet_key"]

        # Check if document with same filename exists (overwrite)
        existing = await conn.fetchrow(
            "SELECT id, minio_path FROM documents WHERE tenant_id = $1::uuid AND filename = $2",
            tenant_id, file.filename
        )

    encrypted_bytes = encryption_service.encrypt(file_bytes, fernet_key)

    if existing:
        doc_id = str(existing["id"])
        minio_path = f"{tenant_id}/{doc_id}/{file.filename}"
        # Delete old MinIO object and chunks
        try:
            await delete_object(existing["minio_path"])
        except Exception:
            pass
        await delete_document_chunks(tenant_id, doc_id)
        await upload_object(minio_path, encrypted_bytes)
        async with pool.acquire() as conn:
            row = await conn.fetchrow(
                """
                UPDATE documents
                SET minio_path=$1, size_bytes=$2, uploader_id=$3::uuid, updated_at=NOW()
                WHERE id=$4::uuid
                RETURNING id, tenant_id, uploader_id, filename, size_bytes, created_at, updated_at
                """,
                minio_path, len(file_bytes), user_id, doc_id
            )
    else:
        doc_id = str(uuid.uuid4())
        minio_path = f"{tenant_id}/{doc_id}/{file.filename}"
        await upload_object(minio_path, encrypted_bytes)
        async with pool.acquire() as conn:
            row = await conn.fetchrow(
                """
                INSERT INTO documents (id, tenant_id, uploader_id, filename, minio_path, size_bytes)
                VALUES ($1::uuid, $2::uuid, $3::uuid, $4, $5, $6)
                RETURNING id, tenant_id, uploader_id, filename, size_bytes, created_at, updated_at
                """,
                doc_id, tenant_id, user_id, file.filename, minio_path, len(file_bytes)
            )

    await push_indexing_job(tenant_id, doc_id, minio_path)
    await write_audit_log(pool, tenant_id, "document_upload", "document", user_id, doc_id)

    return DocumentResponse(
        document_id=str(row["id"]),
        filename=row["filename"],
        size_bytes=row["size_bytes"],
        uploader_id=str(row["uploader_id"]),
        created_at=row["created_at"],
        updated_at=row["updated_at"],
    )


@router.get("", response_model=list[DocumentResponse])
async def list_documents(current_user: dict = Depends(get_current_user)):
    pool = await get_pool()
    async with pool.acquire() as conn:
        rows = await conn.fetch(
            """
            SELECT id, uploader_id, filename, size_bytes, created_at, updated_at
            FROM documents WHERE tenant_id = $1::uuid ORDER BY created_at DESC
            """,
            current_user["tenant_id"]
        )
    return [
        DocumentResponse(
            document_id=str(r["id"]),
            filename=r["filename"],
            size_bytes=r["size_bytes"],
            uploader_id=str(r["uploader_id"]),
            created_at=r["created_at"],
            updated_at=r["updated_at"],
        )
        for r in rows
    ]


@router.get("/{document_id}", response_model=DocumentResponse)
async def get_document(document_id: str, current_user: dict = Depends(get_current_user)):
    pool = await get_pool()
    async with pool.acquire() as conn:
        row = await conn.fetchrow(
            """
            SELECT id, uploader_id, filename, size_bytes, created_at, updated_at
            FROM documents WHERE id = $1::uuid AND tenant_id = $2::uuid
            """,
            document_id, current_user["tenant_id"]
        )
    if not row:
        raise HTTPException(status_code=404, detail="Document not found")
    return DocumentResponse(
        document_id=str(row["id"]),
        filename=row["filename"],
        size_bytes=row["size_bytes"],
        uploader_id=str(row["uploader_id"]),
        created_at=row["created_at"],
        updated_at=row["updated_at"],
    )


@router.delete("/{document_id}")
async def delete_document(document_id: str, current_user: dict = Depends(require_owner)):
    pool = await get_pool()
    async with pool.acquire() as conn:
        row = await conn.fetchrow(
            "SELECT id, minio_path FROM documents WHERE id = $1::uuid AND tenant_id = $2::uuid",
            document_id, current_user["tenant_id"]
        )
        if not row:
            raise HTTPException(status_code=404, detail="Document not found")

        try:
            await delete_object(row["minio_path"])
        except Exception:
            pass

        await conn.execute("DELETE FROM documents WHERE id = $1::uuid", document_id)

    await delete_document_chunks(current_user["tenant_id"], document_id)

    await write_audit_log(
        pool, current_user["tenant_id"], "document_delete", "document",
        current_user["user_id"], document_id
    )
    return {"message": "deleted"}
