from fastapi import APIRouter, HTTPException, Depends
from pydantic import BaseModel
from app.models import AuthResponse, UserResponse
from app.services.key_service import generate_and_store_tenant_key
from app.services.audit_service import write_audit_log
from app.dependencies import get_current_user
from app.services.auth_service import create_jwt
from app.database import get_pool

router = APIRouter(prefix="/auth", tags=["auth"])


class DevLoginRequest(BaseModel):
    email: str


@router.post("/login", response_model=AuthResponse)
async def dev_login(body: DevLoginRequest):
    """Dev login — creates a user+tenant on first login, no OAuth required."""
    pool = await get_pool()
    email = body.email.strip().lower()
    if not email or "@" not in email:
        raise HTTPException(status_code=400, detail="Valid email required")

    async with pool.acquire() as conn:
        user = await conn.fetchrow(
            "SELECT id, tenant_id, email, role FROM users WHERE email = $1", email
        )
        if user:
            return AuthResponse(
                access_token=create_jwt(dict(user)),
                user=UserResponse(
                    user_id=str(user["id"]),
                    tenant_id=str(user["tenant_id"]),
                    email=user["email"],
                    role=user["role"],
                )
            )

        # New user — provision tenant + key + user
        domain = email.split("@")[1]
        tenant = await conn.fetchrow(
            "INSERT INTO tenants (name) VALUES ($1) RETURNING id", domain
        )
        tenant_id = str(tenant["id"])

    await generate_and_store_tenant_key(pool, tenant_id)

    async with pool.acquire() as conn:
        new_user = await conn.fetchrow(
            """
            INSERT INTO users (tenant_id, email, google_id, role)
            VALUES ($1::uuid, $2, $3, 'owner')
            RETURNING id, tenant_id, email, role
            """,
            tenant_id, email, email  # use email as google_id placeholder
        )

    await write_audit_log(pool, tenant_id, "user_created", "user", str(new_user["id"]), str(new_user["id"]))

    token = create_jwt(dict(new_user))
    return AuthResponse(
        access_token=token,
        user=UserResponse(
            user_id=str(new_user["id"]),
            tenant_id=str(new_user["tenant_id"]),
            email=new_user["email"],
            role=new_user["role"],
        )
    )


@router.get("/me", response_model=UserResponse)
async def get_me(current_user: dict = Depends(get_current_user)):
    return UserResponse(
        user_id=current_user["user_id"],
        tenant_id=current_user["tenant_id"],
        email=current_user["email"],
        role=current_user["role"],
    )
