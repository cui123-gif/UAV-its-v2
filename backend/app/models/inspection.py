"""检测结果、危害评估、人工复核（before/after 快照可追溯）。"""
import json
from datetime import datetime

from sqlalchemy import BIGINT, DECIMAL, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base
from app.models.mixin import IdMixin, TimeMixin


class ReviewSubmission(Base, IdMixin, TimeMixin):
    __tablename__ = "review_submissions"
    id: Mapped[int] = mapped_column(BIGINT().with_variant(Integer(), "sqlite"), primary_key=True, autoincrement=True)
    scope: Mapped[str] = mapped_column(String(20), nullable=False)
    scope_id: Mapped[int] = mapped_column(BIGINT, nullable=False, index=True)
    submitted_by: Mapped[int | None] = mapped_column(BIGINT)
    detection_ids: Mapped[str] = mapped_column(Text, nullable=False)
    evidence_refs: Mapped[str] = mapped_column(Text, nullable=False)
    note: Mapped[str | None] = mapped_column(String(500))
    empty_reviewed_by: Mapped[int | None] = mapped_column(BIGINT)
    empty_reviewed_at: Mapped[datetime | None] = mapped_column(DateTime)

    def to_dict(self):
        return {"id": self.id, "scope": self.scope, "scope_id": self.scope_id,
                "submitted_by": self.submitted_by, "detection_ids": json.loads(self.detection_ids),
                "note": self.note, "evidence_refs": json.loads(self.evidence_refs), "submitted_at": self.created_at.isoformat() if self.created_at else None,
                "empty_reviewed_by": self.empty_reviewed_by,
                "empty_reviewed_at": self.empty_reviewed_at.isoformat() if self.empty_reviewed_at else None}


class Detection(Base, IdMixin, TimeMixin):
    __tablename__ = "detections"

    image_id: Mapped[int] = mapped_column(
        BIGINT, ForeignKey("images.id", ondelete="CASCADE"), nullable=False, index=True
    )
    task_id: Mapped[int | None] = mapped_column(
        BIGINT, ForeignKey("tasks.id", ondelete="SET NULL"), index=True
    )
    model_version_id: Mapped[int | None] = mapped_column(
        BIGINT, ForeignKey("model_versions.id", ondelete="SET NULL")
    )
    source_model_id: Mapped[str | None] = mapped_column(String(80), index=True)
    source_model_sha256: Mapped[str | None] = mapped_column(String(64))
    category: Mapped[str | None] = mapped_column(String(2))      # A/B/C
    cls: Mapped[str] = mapped_column(String(30), nullable=False, index=True)
    conf: Mapped[float | None] = mapped_column(DECIMAL(5, 4))
    bbox_x: Mapped[float | None] = mapped_column(DECIMAL(8, 3))
    bbox_y: Mapped[float | None] = mapped_column(DECIMAL(8, 3))
    bbox_w: Mapped[float | None] = mapped_column(DECIMAL(8, 3))
    bbox_h: Mapped[float | None] = mapped_column(DECIMAL(8, 3))
    area_ratio: Mapped[float | None] = mapped_column(DECIMAL(6, 4))
    level: Mapped[int | None] = mapped_column(Integer, index=True)   # 1~4
    review_status: Mapped[str] = mapped_column(
        String(20), default="pending", server_default="pending", index=True
    )
    # Historical rows were already published to the queue before handoff existed.
    submission_status: Mapped[str] = mapped_column(String(20), default="legacy", server_default="legacy", index=True)
    submission_batch_id: Mapped[int | None] = mapped_column(BIGINT, index=True)
    submitted_by: Mapped[int | None] = mapped_column(BIGINT)
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime)
    return_reason: Mapped[str | None] = mapped_column(String(500))
    suspect: Mapped[int] = mapped_column(Integer, default=0, server_default="0")  # 低置信疑似

    def bbox_abs(self, width: int | None, height: int | None) -> list[int] | None:
        coordinates = (self.bbox_x, self.bbox_y, self.bbox_w, self.bbox_h)
        if not width or not height or None in coordinates:
            return None
        return [
            int(float(self.bbox_x) * width), int(float(self.bbox_y) * height),
            int(float(self.bbox_w) * width), int(float(self.bbox_h) * height),
        ]

    def snapshot(self) -> dict:
        return {
            "cls": self.cls, "category": self.category,
            "source_model_id": self.source_model_id,
            "source_model_sha256": self.source_model_sha256,
            "conf": float(self.conf) if self.conf is not None else None,
            "level": self.level, "review_status": self.review_status,
            "submission_status": self.submission_status,
            "area_ratio": float(self.area_ratio) if self.area_ratio is not None else None,
            "bbox": [float(value) if value is not None else None
                     for value in (self.bbox_x, self.bbox_y, self.bbox_w, self.bbox_h)],
        }

    def to_dict(self, image: "object | None" = None) -> dict:
        from app.models.task import Image  # 局部导入避免循环
        from app.core.constants import category_name
        img = image if isinstance(image, Image) else None
        cls_name = category_name(self.cls)
        return {
            "id": self.id, "image_id": self.image_id, "task_id": self.task_id,
            "model_version_id": self.model_version_id,
            "source_model_sha256": self.source_model_sha256,
            "source_model_id": self.source_model_id, "category": self.category,
            "cls": self.cls, "cls_name": cls_name,
            "conf": float(self.conf) if self.conf is not None else None,
            "bbox": [float(self.bbox_x or 0), float(self.bbox_y or 0),
                     float(self.bbox_w or 0), float(self.bbox_h or 0)],
            "bbox_abs": self.bbox_abs(img.width, img.height) if img else None,
            "area_ratio": float(self.area_ratio) if self.area_ratio is not None else None,
            "level": self.level, "review_status": self.review_status,
            "submission_status": self.submission_status,
            "submission_status": self.submission_status,
            "submission_batch_id": self.submission_batch_id,
            "submitted_by": self.submitted_by,
            "submitted_at": self.submitted_at.isoformat() if self.submitted_at else None,
            "return_reason": self.return_reason,
            "suspect": bool(self.suspect),
            "image": img.to_dict() if img else None,
        }


class Assessment(Base, IdMixin, TimeMixin):
    __tablename__ = "assessments"

    detection_id: Mapped[int] = mapped_column(
        BIGINT, ForeignKey("detections.id", ondelete="CASCADE"), nullable=False,
        unique=True, index=True
    )
    level: Mapped[int | None] = mapped_column(Integer, index=True)
    dimensions: Mapped[str | None] = mapped_column(Text)   # JSON {severity,extent,development,urgency}
    risk_index: Mapped[float | None] = mapped_column(DECIMAL(5, 2))
    cause_analysis: Mapped[str | None] = mapped_column(Text)
    suggestion: Mapped[str | None] = mapped_column(Text)
    est_cost: Mapped[float | None] = mapped_column(DECIMAL(10, 2))
    source: Mapped[str] = mapped_column(String(20), default="auto", server_default="auto")
    assessor_id: Mapped[int | None] = mapped_column(
        BIGINT, ForeignKey("users.id", ondelete="SET NULL")
    )

    def to_dict(self) -> dict:
        return {
            "id": self.id, "detection_id": self.detection_id, "level": self.level,
            "dimensions": json.loads(self.dimensions) if self.dimensions else None,
            "risk_index": float(self.risk_index) if self.risk_index is not None else None,
            "cause_analysis": self.cause_analysis, "suggestion": self.suggestion,
            "est_cost": float(self.est_cost) if self.est_cost is not None else None,
            "source": self.source, "assessor_id": self.assessor_id,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }


class Review(Base, IdMixin, TimeMixin):
    __tablename__ = "reviews"

    detection_id: Mapped[int] = mapped_column(
        BIGINT, ForeignKey("detections.id", ondelete="CASCADE"), nullable=False, index=True
    )
    reviewer_id: Mapped[int | None] = mapped_column(
        BIGINT, ForeignKey("users.id", ondelete="SET NULL"), index=True
    )
    action: Mapped[str] = mapped_column(String(20), nullable=False)
    before_value: Mapped[str | None] = mapped_column(Text)  # JSON 快照
    after_value: Mapped[str | None] = mapped_column(Text)   # JSON 快照
    comment: Mapped[str | None] = mapped_column(String(500))

    def to_dict(self) -> dict:
        return {
            "id": self.id, "detection_id": self.detection_id, "reviewer_id": self.reviewer_id,
            "action": self.action,
            "before_value": json.loads(self.before_value) if self.before_value else None,
            "after_value": json.loads(self.after_value) if self.after_value else None,
            "comment": self.comment,
            "created_at": self.created_at.isoformat() if getattr(self, "created_at", None) else None,
        }
