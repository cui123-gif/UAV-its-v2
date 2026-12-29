"""巡检任务（状态机核心）与影像元数据。影像本体存磁盘，库内只存相对路径。"""
from datetime import datetime

from sqlalchemy import (
    BIGINT, Date, DateTime, DECIMAL, ForeignKey, Integer, String, Text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base
from app.models.mixin import IdMixin, TimeMixin


class Task(Base, IdMixin, TimeMixin):
    __tablename__ = "tasks"

    code: Mapped[str] = mapped_column(String(30), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    description: Mapped[str | None] = mapped_column(String(500))
    road_id: Mapped[int | None] = mapped_column(
        BIGINT, ForeignKey("roads.id", ondelete="SET NULL"), index=True
    )
    route_id: Mapped[int | None] = mapped_column(
        BIGINT, ForeignKey("flight_routes.id", ondelete="SET NULL")
    )
    device_id: Mapped[int | None] = mapped_column(
        BIGINT, ForeignKey("devices.id", ondelete="SET NULL")
    )
    operator_id: Mapped[int | None] = mapped_column(
        BIGINT, ForeignKey("users.id", ondelete="SET NULL"), index=True
    )
    status: Mapped[str] = mapped_column(
        String(20), default="pending", server_default="pending", index=True
    )
    planned_date: Mapped[object | None] = mapped_column(Date, index=True)
    started_at: Mapped[datetime | None] = mapped_column(DateTime)
    ended_at: Mapped[datetime | None] = mapped_column(DateTime)
    total_waypoints: Mapped[int | None] = mapped_column(Integer)
    checkpoint_waypoint: Mapped[int | None] = mapped_column(Integer)  # 断点续飞
    progress_percent: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    image_count: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    abort_reason: Mapped[str | None] = mapped_column(String(255))
    cancel_reason: Mapped[str | None] = mapped_column(String(255))

    def to_dict(self) -> dict:
        return {
            "id": self.id, "code": self.code, "name": self.name,
            "description": self.description, "road_id": self.road_id,
            "route_id": self.route_id, "device_id": self.device_id,
            "operator_id": self.operator_id, "status": self.status,
            "planned_date": str(self.planned_date) if self.planned_date else None,
            "started_at": self.started_at.isoformat() if self.started_at else None,
            "ended_at": self.ended_at.isoformat() if self.ended_at else None,
            "total_waypoints": self.total_waypoints,
            "checkpoint_waypoint": self.checkpoint_waypoint,
            "progress_percent": self.progress_percent, "image_count": self.image_count,
            "abort_reason": self.abort_reason, "cancel_reason": self.cancel_reason,
        }


class Image(Base, IdMixin, TimeMixin):
    __tablename__ = "images"

    task_id: Mapped[int | None] = mapped_column(
        BIGINT, ForeignKey("tasks.id", ondelete="SET NULL"), index=True
    )
    filename: Mapped[str] = mapped_column(String(255), nullable=False)
    storage_path: Mapped[str] = mapped_column(String(255), nullable=False)
    format: Mapped[str] = mapped_column(String(10), nullable=False)  # JPEG/TIFF/MP4
    size_bytes: Mapped[int] = mapped_column(BIGINT, nullable=False)
    width: Mapped[int | None] = mapped_column(Integer)
    height: Mapped[int | None] = mapped_column(Integer)
    shoot_time: Mapped[datetime | None] = mapped_column(DateTime, index=True)
    gps_lat: Mapped[float | None] = mapped_column(DECIMAL(10, 7))
    gps_lng: Mapped[float | None] = mapped_column(DECIMAL(10, 7))
    gps_alt: Mapped[float | None] = mapped_column(DECIMAL(8, 2))
    waypoint_index: Mapped[int | None] = mapped_column(Integer)
    checksum: Mapped[str | None] = mapped_column(String(64), index=True)
    detect_status: Mapped[str] = mapped_column(
        String(20), default="undetected", server_default="undetected"
    )
    uploader_id: Mapped[int | None] = mapped_column(
        BIGINT, ForeignKey("users.id", ondelete="SET NULL")
    )
    meta_raw: Mapped[str | None] = mapped_column(Text)

    def to_dict(self) -> dict:
        from app.services.media_access import signed_image_url

        return {
            "id": self.id, "task_id": self.task_id, "filename": self.filename,
            "storage_path": self.storage_path, "url": signed_image_url(self.storage_path),
            "format": self.format, "size_bytes": self.size_bytes,
            "width": self.width, "height": self.height,
            "shoot_time": self.shoot_time.isoformat() if self.shoot_time else None,
            "gps_lat": float(self.gps_lat) if self.gps_lat is not None else None,
            "gps_lng": float(self.gps_lng) if self.gps_lng is not None else None,
            "gps_alt": float(self.gps_alt) if self.gps_alt is not None else None,
            "waypoint_index": self.waypoint_index, "checksum": self.checksum,
            "detect_status": self.detect_status,
        }
