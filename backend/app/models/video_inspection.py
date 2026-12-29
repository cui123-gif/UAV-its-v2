"""Persistent video inspection jobs and their positive frame associations."""
import json
from datetime import datetime

from sqlalchemy import BIGINT, DECIMAL, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base
from app.models.mixin import IdMixin, TimeMixin


class VideoInspectionJob(Base, IdMixin, TimeMixin):
    __tablename__ = "video_inspection_jobs"

    task_id: Mapped[int] = mapped_column(BIGINT, ForeignKey("tasks.id", ondelete="CASCADE"), nullable=False, index=True)
    uploader_id: Mapped[int | None] = mapped_column(BIGINT, ForeignKey("users.id", ondelete="SET NULL"), index=True)
    filename: Mapped[str] = mapped_column(String(255), nullable=False)
    storage_path: Mapped[str] = mapped_column(String(255), nullable=False)
    video_format: Mapped[str] = mapped_column(String(10), nullable=False)
    size_bytes: Mapped[int] = mapped_column(BIGINT, nullable=False)
    checksum: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    status: Mapped[str] = mapped_column(String(20), default="queued", server_default="queued", index=True)
    progress_percent: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    sample_interval_seconds: Mapped[float] = mapped_column(DECIMAL(6, 2), default=0.5, server_default="0.5")
    total_frames: Mapped[int | None] = mapped_column(Integer)
    sampled_frames: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    positive_frames: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    detection_count: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    result_image_ids: Mapped[str | None] = mapped_column(Text)
    error_message: Mapped[str | None] = mapped_column(String(500))
    started_at: Mapped[datetime | None] = mapped_column(DateTime)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime)

    def to_dict(self) -> dict:
        try:
            image_ids = json.loads(self.result_image_ids) if self.result_image_ids else []
        except (TypeError, json.JSONDecodeError):
            image_ids = []
        return {
            "id": self.id, "task_id": self.task_id, "uploader_id": self.uploader_id,
            "filename": self.filename, "format": self.video_format,
            "size_bytes": self.size_bytes, "checksum": self.checksum,
            "status": self.status, "progress_percent": self.progress_percent,
            "sample_interval_seconds": float(self.sample_interval_seconds),
            "total_frames": self.total_frames, "sampled_frames": self.sampled_frames,
            "positive_frames": self.positive_frames, "detection_count": self.detection_count,
            "result_image_ids": image_ids, "error_message": self.error_message,
            "started_at": self.started_at.isoformat() if self.started_at else None,
            "finished_at": self.finished_at.isoformat() if self.finished_at else None,
            "created_at": self.created_at.isoformat() if getattr(self, "created_at", None) else None,
            "updated_at": self.updated_at.isoformat() if getattr(self, "updated_at", None) else None,
        }


class VideoJobFrame(Base, IdMixin, TimeMixin):
    __tablename__ = "video_job_frames"
    __table_args__ = (
        UniqueConstraint("job_id", "image_id", name="uq_video_job_frame_image"),
        UniqueConstraint("job_id", "frame_index", name="uq_video_job_frame_index"),
    )

    job_id: Mapped[int] = mapped_column(BIGINT, ForeignKey("video_inspection_jobs.id", ondelete="CASCADE"), nullable=False, index=True)
    image_id: Mapped[int] = mapped_column(BIGINT, ForeignKey("images.id", ondelete="CASCADE"), nullable=False, index=True)
    frame_index: Mapped[int] = mapped_column(Integer, nullable=False)
    timestamp_ms: Mapped[int] = mapped_column(BIGINT, nullable=False)
