from fastapi import APIRouter, HTTPException, Depends
from app.models import UpdateRoleRequest
from app.dependencies import get_current_user, require_owner
from app.database import get_pool
from app.services.audit_service import write_audit_log

router = APIRouter(prefix="/users", tags=["users"])


@router.put("/{user_id}/role")
async def update_role(
    user_id: str,
    body: UpdateRoleRequest,
    current_user: dict = Depends(require_owner),
):
    if body.role not in ("owner", "reader"):
        raise HTTPException(status_code=400, detail="Role must be 'owner' or 'reader'")

    pool = await get_pool()
    async with pool.acquire() as conn:
        row = await conn.fetchrow(
            "SELECT id, tenant_id FROM users WHERE id = $1::uuid",
            user_id
        )
        if not row:
            raise HTTPException(status_code=404, detail="User not found")
        if str(row["tenant_id"]) != current_user["tenant_id"]:
            raise HTTPException(status_code=403, detail="Cannot modify users outside your tenant")

        await conn.execute(
            "UPDATE users SET role = $1 WHERE id = $2::uuid",
            body.role, user_id
        )

    await write_audit_log(
        pool,
        tenant_id=current_user["tenant_id"],
        user_id=current_user["user_id"],
        action="user_role_update",
        resource_type="user",
        resource_id=user_id,
        metadata={"new_role": body.role},
    )

    return {"message": "Role updated", "user_id": user_id, "role": body.role}
