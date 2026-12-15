"""模型版本、系统参数、审计日志。"""
import json

from sqlalchemy import BIGINT, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base
from app.models.mixin import IdMixin, TimeMixin


class ModelVersion(Base, IdMixin, TimeMixin):
    __tablename__ = "model_versions"

    name: Mapped[str] = mapped_column(String(60), nullable=False)
    version: Mapped[str] = mapped_column(String(20), nullable=False)
    file_path: Mapped[str | None] = mapped_column(String(255))
    artifact_sha256: Mapped[str | None] = mapped_column(String(64), unique=True, index=True)
    classes: Mapped[str | None] = mapped_column(Text)   # JSON 类别列表
    long_tail_classes: Mapped[str | None] = mapped_column(Text)  # JSON 长尾类别数组
    input_size: Mapped[int] = mapped_column(Integer, default=640, server_default="640")
    metrics: Mapped[str | None] = mapped_column(Text)   # JSON {map,precision,recall}
    is_active: Mapped[bool] = mapped_column(Integer, default=0, server_default="0")  # type: ignore[assignment]
    remark: Mapped[str | None] = mapped_column(String(255))

    def to_dict(self) -> dict:
        return {
            "id": self.id, "name": self.name, "version": self.version,
            "file_path": self.file_path,
            "artifact_sha256": self.artifact_sha256,
            "classes": json.loads(self.classes) if self.classes else None,
            "input_size": self.input_size,
            "metrics": json.loads(self.metrics) if self.metrics else None,
            "is_active": bool(self.is_active), "remark": self.remark,
        }


class SysParam(Base):
    __tablename__ = "sys_params"

    param_key: Mapped[str] = mapped_column(String(50), primary_key=True)
    param_value: Mapped[str | None] = mapped_column(String(255))
    description: Mapped[str | None] = mapped_column(String(255))
    updated_by: Mapped[int | None] = mapped_column(
        BIGINT, ForeignKey("users.id", ondelete="SET NULL")
    )
    updated_at: Mapped[str | None] = mapped_column(String(30))

    def to_dict(self) -> dict:
        return {
            "param_key": self.param_key, "param_value": self.param_value,
            "description": self.description, "updated_by": self.updated_by,
            "updated_at": self.updated_at,
        }


class AuditLog(Base, IdMixin):
    __tablename__ = "audit_logs"

    user_id: Mapped[int | None] = mapped_column(
        BIGINT, ForeignKey("users.id", ondelete="SET NULL"), index=True
    )
    username: Mapped[str | None] = mapped_column(String(50))
    action: Mapped[str] = mapped_column(String(50), nullable=False, index=True)
    target: Mapped[str | None] = mapped_column(String(100))
    detail: Mapped[str | None] = mapped_column(Text)
    ip: Mapped[str | None] = mapped_column(String(45))
    result: Mapped[str] = mapped_column(String(10), default="success", server_default="success")
    created_at: Mapped[str | None] = mapped_column(String(30), index=True)

    def to_dict(self) -> dict:
        return {
            "id": self.id, "user_id": self.user_id, "username": self.username,
            "action": self.action, "target": self.target,
            "detail": json.loads(self.detail) if self.detail else None,
            "ip": self.ip, "result": self.result, "created_at": self.created_at,
        }
