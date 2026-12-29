"""Immutable submitted maintenance manuals linked to the existing work-order lifecycle."""
import json
from datetime import datetime

from sqlalchemy import BIGINT, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base
from app.models.mixin import TimeMixin


class MaintenanceManual(Base, TimeMixin):
    __tablename__ = "maintenance_manuals"

    id: Mapped[int] = mapped_column(BIGINT().with_variant(Integer(), "sqlite"), primary_key=True, autoincrement=True)
    detection_id: Mapped[int] = mapped_column(BIGINT, ForeignKey("detections.id", ondelete="RESTRICT"), index=True)
    review_id: Mapped[int | None] = mapped_column(BIGINT, ForeignKey("reviews.id", ondelete="SET NULL"))
    order_id: Mapped[int | None] = mapped_column(BIGINT, ForeignKey("work_orders.id", ondelete="RESTRICT"), unique=True)
    snapshot: Mapped[str] = mapped_column(Text, nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    model: Mapped[str] = mapped_column(String(120), nullable=False)
    generated_by: Mapped[int | None] = mapped_column(BIGINT)
    submitted_by: Mapped[int | None] = mapped_column(BIGINT)
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime)
    revision: Mapped[int] = mapped_column(Integer, default=1, server_default="1", nullable=False)

    def to_dict(self):
        return {
            "id": self.id, "detection_id": self.detection_id, "review_id": self.review_id,
            "order_id": self.order_id, "snapshot": json.loads(self.snapshot),
            "location": json.loads(self.snapshot).get("location"),
            "content": json.loads(self.content), "model": self.model,
            "generated_by": self.generated_by, "submitted_by": self.submitted_by,
            "submitted_at": self.submitted_at.isoformat() if self.submitted_at else None,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
            "revision": self.revision,
        }
