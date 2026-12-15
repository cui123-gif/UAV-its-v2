"""难例池：人工复核结论与 VLM 判定差异采集，用于反哺小模型重训。"""
from app.db import Base
from app.models.mixin import IdMixin, TimeMixin
from sqlalchemy import BIGINT, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column


class HardExample(Base, IdMixin, TimeMixin):
    __tablename__ = "hard_examples"

    detection_id: Mapped[int | None] = mapped_column(
        BIGINT, ForeignKey("detections.id", ondelete="SET NULL"), index=True
    )
    vlm_judgement_id: Mapped[int | None] = mapped_column(
        BIGINT, ForeignKey("ai_judgements.id", ondelete="CASCADE"), index=True
    )
    vlm_cls: Mapped[str | None] = mapped_column(String(30))
    vlm_level: Mapped[int | None] = mapped_column(Integer)
    human_cls: Mapped[str | None] = mapped_column(String(30))
    human_level: Mapped[int | None] = mapped_column(Integer)
    diff_type: Mapped[str] = mapped_column(
        String(20), nullable=False, default="class_diff", index=True
    )
    annotate_status: Mapped[str] = mapped_column(
        String(20), nullable=False, default="pending", server_default="pending", index=True
    )
    reviewer_id: Mapped[int | None] = mapped_column(
        BIGINT, ForeignKey("users.id", ondelete="SET NULL")
    )