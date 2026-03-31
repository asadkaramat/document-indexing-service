from fastapi import APIRouter, HTTPException, Depends
from app.models import TenantUserResponse
from app.dependencies import get_current_user
from app.database import get_pool

router = APIRouter(prefix="/tenants", tags=["tenants"])


@router.get("/{tenant_id}/users", response_model=list[TenantUserResponse])
async def list_tenant_users(
    tenant_id: str,
    current_user: dict = Depends(get_current_user),
):
    if current_user["tenant_id"] != tenant_id:
        raise HTTPException(status_code=403, detail="Access denied")

    pool = await get_pool()
    async with pool.acquire() as conn:
        rows = await conn.fetch(
            "SELECT id, email, role, created_at FROM users WHERE tenant_id = $1::uuid ORDER BY created_at",
            tenant_id
        )

    return [
        TenantUserResponse(
            user_id=str(r["id"]),
            email=r["email"],
            role=r["role"],
            created_at=r["created_at"],
        )
        for r in rows
    ]
