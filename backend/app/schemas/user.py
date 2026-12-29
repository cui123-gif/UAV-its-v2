from pydantic import BaseModel, Field, field_validator

from app.core.constants import ROLES


class UserIn(BaseModel):
    username: str = Field(min_length=3, max_length=50)
    password: str = Field(min_length=8, max_length=128)
    real_name: str | None = None
    role: str
    phone: str | None = None
    org: str | None = None

    @field_validator("role")
    @classmethod
    def valid_role(cls, v: str) -> str:
        if v not in ROLES:
            raise ValueError(f"角色必须是 {ROLES} 之一")
        return v


class UserUpdate(BaseModel):
    real_name: str | None = None
    role: str | None = None
    phone: str | None = None
    org: str | None = None
    status: str | None = None

    @field_validator("role")
    @classmethod
    def valid_role(cls, value: str | None) -> str | None:
        if value is not None and value not in ROLES:
            raise ValueError(f"角色必须是 {ROLES} 之一")
        return value

    @field_validator("status")
    @classmethod
    def valid_status(cls, value: str | None) -> str | None:
        if value is not None and value not in {"active", "disabled"}:
            raise ValueError("状态必须是 active 或 disabled")
        return value


class ResetPasswordIn(BaseModel):
    new_password: str = Field(min_length=8, max_length=128)
