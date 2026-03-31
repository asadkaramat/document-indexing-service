from pydantic import BaseModel
from typing import Optional
from datetime import datetime


class GoogleAuthRequest(BaseModel):
    code: str
    redirect_uri: str


class UserResponse(BaseModel):
    user_id: str
    tenant_id: str
    email: str
    role: str


class AuthResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserResponse


class UpdateRoleRequest(BaseModel):
    role: str  # "owner" | "reader"


class TenantUserResponse(BaseModel):
    user_id: str
    email: str
    role: str
    created_at: datetime
