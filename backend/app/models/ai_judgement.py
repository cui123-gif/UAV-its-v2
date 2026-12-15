"""VLM 判定记录与判定候选（独立存储，不污染 detections 主表）。"""
from datetime import datetime

from sqlalchemy import (
    BIGINT, DECIMAL, Boolean, DateTime, ForeignKey, Integer, String, Text, func,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base
from app.models.mixin import IdMixin


class AiJudgementCandidate(Base, IdMixin):
    __tablename__ = "ai_judgement_candidates"

    source: Mapped[str] = mapped_column(String(20), nullable=False, index=True)
    image_id: Mapped[int] = mapped_column(
        BIGINT, ForeignKey("images.id", ondelete="CASCADE"), nullable=False, index=True
    )
    detection_id: Mapped[int | None] = mapped_column(
        BIGINT, ForeignKey("detections.id", ondelete="SET NULL"), index=True
    )
    video_job_id: Mapped[int | None] = mapped_column(
        BIGINT, ForeignKey("video_inspection_jobs.id", ondelete="SET NULL")
    )
    frame_index: Mapped[int | None] = mapped_column(Integer)
    conf_low: Mapped[float | None] = mapped_column(DECIMAL(5, 4))
    conf_high: Mapped[float | None] = mapped_column(DECIMAL(5, 4))
    sample_interval_seconds: Mapped[float | None] = mapped_column(DECIMAL(6, 2))
    roi_bbox: Mapped[str | None] = mapped_column(String(100))
    roi_checksum: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    context_json: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), nullable=False
    )


class AiJudgement(Base, IdMixin):
    __tablename__ = "ai_judgements"

    image_id: Mapped[int] = mapped_column(
        BIGINT, ForeignKey("images.id", ondelete="CASCADE"), nullable=False, index=True
    )
    detection_id: Mapped[int | None] = mapped_column(
        BIGINT, ForeignKey("detections.id", ondelete="SET NULL"), index=True
    )
    candidate_id: Mapped[int | None] = mapped_column(
        BIGINT, ForeignKey("ai_judgement_candidates.id", ondelete="SET NULL")
    )
    model_id: Mapped[str | None] = mapped_column(String(80), index=True)
    model_version_id: Mapped[int | None] = mapped_column(
        BIGINT, ForeignKey("model_versions.id", ondelete="SET NULL")
    )
    prompt_version: Mapped[str | None] = mapped_column(String(20))
    is_disease: Mapped[bool | None] = mapped_column(Boolean)
    cls: Mapped[str | None] = mapped_column(String(30))
    severity_hint: Mapped[str | None] = mapped_column(String(50))
    evidence: Mapped[str | None] = mapped_column(Text)
    confidence: Mapped[float | None] = mapped_column(DECIMAL(5, 4))
    is_decidable: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, default="judged", server_default="judged", index=True
    )
    latency_ms: Mapped[int | None] = mapped_column(Integer)
    token_usage: Mapped[int | None] = mapped_column(Integer)
    audit_trail: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), nullable=False, index=True
    )