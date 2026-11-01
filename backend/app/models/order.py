"""养护工单 + 工单时间线（独立小表，便于追溯查询）。"""
from datetime import datetime

from sqlalchemy import BIGINT, Date, DateTime, DECIMAL, ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base
from app.models.mixin import IdMixin, TimeMixin


class WorkOrder(Base, IdMixin, TimeMixin):
    __tablename__ = "work_orders"

    code: Mapped[str] = mapped_column(String(30), unique=True, nullable=False)
    title: Mapped[str] = mapped_column(String(150), nullable=False)
    detection_id: Mapped[int | None] = mapped_column(
        BIGINT, ForeignKey("detections.id", ondelete="SET NULL"), index=True
    )
    assessment_id: Mapped[int | None] = mapped_column(
        BIGINT, ForeignKey("assessments.id", ondelete="SET NULL")
    )
    priority: Mapped[str] = mapped_column(String(10), default="normal", server_default="normal")
    status: Mapped[str] = mapped_column(
        String(20), default="pending", server_default="pending", index=True
    )
    creator_id: Mapped[int | None] = mapped_column(
        BIGINT, ForeignKey("users.id", ondelete="SET NULL")
    )
    assignee_id: Mapped[int | None] = mapped_column(
        BIGINT, ForeignKey("users.id", ondelete="SET NULL")
    )
    assignee_unit: Mapped[str | None] = mapped_column(String(100))
    deadline: Mapped[object | None] = mapped_column(Date, index=True)
    est_cost: Mapped[float | None] = mapped_column(DECIMAL(10, 2))
    actual_cost: Mapped[float | None] = mapped_column(DECIMAL(10, 2))
    finish_note: Mapped[str | None] = mapped_column(String(500))

    def to_dict(self) -> dict:
        return {
            "id": self.id, "code": self.code, "title": self.title,
            "detection_id": self.detection_id, "assessment_id": self.assessment_id,
            "priority": self.priority, "status": self.status,
            "creator_id": self.creator_id, "assignee_id": self.assignee_id,
            "assignee_unit": self.assignee_unit,
            "deadline": str(self.deadline) if self.deadline else None,
            "est_cost": float(self.est_cost) if self.est_cost is not None else None,
            "actual_cost": float(self.actual_cost) if self.actual_cost is not None else None,
            "finish_note": self.finish_note,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }


class OrderEvent(Base, IdMixin):
    __tablename__ = "order_events"

    order_id: Mapped[int] = mapped_column(
        BIGINT, ForeignKey("work_orders.id", ondelete="CASCADE"), nullable=False, index=True
    )
    event: Mapped[str] = mapped_column(String(30), nullable=False)
    actor_id: Mapped[int | None] = mapped_column(
        BIGINT, ForeignKey("users.id", ondelete="SET NULL")
    )
    actor_name: Mapped[str | None] = mapped_column(String(50))
    note: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)

    def to_dict(self) -> dict:
        return {
            "id": self.id, "order_id": self.order_id, "event": self.event,
            "actor_id": self.actor_id, "actor_name": self.actor_name, "note": self.note,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }
