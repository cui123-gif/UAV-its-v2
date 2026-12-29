"""用户、刷新令牌。"""
from datetime import datetime

from sqlalchemy import BIGINT, Boolean, DateTime, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base
from app.models.mixin import IdMixin, TimeMixin


class User(Base, IdMixin, TimeMixin):
    __tablename__ = "users"

    username: Mapped[str] = mapped_column(String(50), unique=True, nullable=False)
    password_hash: Mapped[str] = mapped_column(String(100), nullable=False)
    real_name: Mapped[str | None] = mapped_column(String(50))
    role: Mapped[str] = mapped_column(String(20), nullable=False, index=True)
    status: Mapped[str] = mapped_column(String(10), default="active", server_default="active")
    must_change_password: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default="0"
    )
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime)
    phone: Mapped[str | None] = mapped_column(String(20))
    org: Mapped[str | None] = mapped_column(String(60))

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "username": self.username,
            "real_name": self.real_name,
            "role": self.role,
            "status": self.status,
            "must_change_password": bool(self.must_change_password),
            "last_login_at": self.last_login_at.isoformat() if self.last_login_at else None,
            "phone": self.phone,
            "org": self.org,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }


class RefreshToken(Base, IdMixin, TimeMixin):
    __tablename__ = "refresh_tokens"

    user_id: Mapped[int] = mapped_column(
        BIGINT, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    revoked: Mapped[bool] = mapped_column(Boolean, default=False, server_default="0")
    ip: Mapped[str | None] = mapped_column(String(45))

    user: Mapped["User"] = relationship(lazy="joined")
