import httpx
import asyncpg
from datetime import datetime, timedelta
from jose import jwt
from app.config import settings
from app.services.key_service import generate_and_store_tenant_key


GOOGLE_TOKEN_URL = "https://oauth2.googleapis.com/token"
GOOGLE_USERINFO_URL = "https://www.googleapis.com/oauth2/v2/userinfo"


async def exchange_google_code(code: str, redirect_uri: str) -> dict:
    async with httpx.AsyncClient() as client:
        token_resp = await client.post(GOOGLE_TOKEN_URL, data={
            "code": code,
            "client_id": settings.google_client_id,
            "client_secret": settings.google_client_secret,
            "redirect_uri": redirect_uri,
            "grant_type": "authorization_code",
        })
        token_resp.raise_for_status()
        access_token = token_resp.json()["access_token"]

        user_resp = await client.get(
            GOOGLE_USERINFO_URL,
            headers={"Authorization": f"Bearer {access_token}"}
        )
        user_resp.raise_for_status()
        return user_resp.json()


async def get_or_create_user(pool: asyncpg.Pool, google_user: dict) -> dict:
    google_id = google_user["id"]
    email = google_user["email"]

    async with pool.acquire() as conn:
        user = await conn.fetchrow(
            "SELECT id, tenant_id, email, role FROM users WHERE google_id = $1",
            google_id
        )
        if user:
            return dict(user)

        # New user — create tenant, key, and user
        email_domain = email.split("@")[1] if "@" in email else email
        tenant = await conn.fetchrow(
            "INSERT INTO tenants (name) VALUES ($1) RETURNING id, name",
            email_domain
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
            tenant_id, email, google_id
        )
        return dict(new_user)


def create_jwt(user: dict) -> str:
    payload = {
        "user_id": str(user["id"]),
        "tenant_id": str(user["tenant_id"]),
        "email": user["email"],
        "role": user["role"],
        "exp": datetime.utcnow() + timedelta(hours=settings.jwt_expiry_hours),
    }
    return jwt.encode(payload, settings.jwt_secret, algorithm=settings.jwt_algorithm)
