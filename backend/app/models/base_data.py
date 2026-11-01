"""基础数据：路段、无人机设备、航线。"""
import json

from sqlalchemy import BIGINT, Date, DECIMAL, ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base
from app.models.mixin import IdMixin, TimeMixin


class Road(Base, IdMixin, TimeMixin):
    __tablename__ = "roads"

    code: Mapped[str] = mapped_column(String(30), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    road_class: Mapped[str | None] = mapped_column(String(20))
    start_stake: Mapped[str | None] = mapped_column(String(20))
    end_stake: Mapped[str | None] = mapped_column(String(20))
    length_km: Mapped[float | None] = mapped_column(DECIMAL(8, 2))
    lane_count: Mapped[int | None] = mapped_column()
    region: Mapped[str | None] = mapped_column(String(60))
    geometry: Mapped[str | None] = mapped_column(Text)  # GeoJSON LineString 文本
    status: Mapped[str] = mapped_column(String(10), default="in_use", server_default="in_use")
    remark: Mapped[str | None] = mapped_column(String(255))

    def to_dict(self) -> dict:
        return {
            "id": self.id, "code": self.code, "name": self.name,
            "road_class": self.road_class, "start_stake": self.start_stake,
            "end_stake": self.end_stake,
            "length_km": float(self.length_km) if self.length_km is not None else None,
            "lane_count": self.lane_count, "region": self.region,
            "geometry": json.loads(self.geometry) if self.geometry else None,
            "status": self.status, "remark": self.remark,
        }


class Device(Base, IdMixin, TimeMixin):
    __tablename__ = "devices"

    code: Mapped[str] = mapped_column(String(30), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    model: Mapped[str | None] = mapped_column(String(60))
    sn: Mapped[str | None] = mapped_column(String(60))
    status: Mapped[str] = mapped_column(String(20), default="idle", server_default="idle")
    max_endurance_min: Mapped[int | None] = mapped_column()
    last_maintain_at: Mapped[object | None] = mapped_column(Date)
    remark: Mapped[str | None] = mapped_column(String(255))

    def to_dict(self) -> dict:
        return {
            "id": self.id, "code": self.code, "name": self.name, "model": self.model,
            "sn": self.sn, "status": self.status,
            "max_endurance_min": self.max_endurance_min,
            "last_maintain_at": str(self.last_maintain_at) if self.last_maintain_at else None,
            "remark": self.remark,
        }


class FlightRoute(Base, IdMixin, TimeMixin):
    __tablename__ = "flight_routes"

    code: Mapped[str] = mapped_column(String(30), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    road_id: Mapped[int | None] = mapped_column(
        BIGINT, ForeignKey("roads.id", ondelete="SET NULL"), index=True
    )
    altitude_m: Mapped[float | None] = mapped_column(DECIMAL(6, 1))
    speed_ms: Mapped[float | None] = mapped_column(DECIMAL(5, 2))
    distance_km: Mapped[float | None] = mapped_column(DECIMAL(8, 2))
    est_duration_min: Mapped[int | None] = mapped_column()
    waypoint_count: Mapped[int | None] = mapped_column()
    kml_path: Mapped[str | None] = mapped_column(String(255))
    waypoints: Mapped[str | None] = mapped_column(Text)  # JSON 数组 [{lat,lng,alt,action}]
    remark: Mapped[str | None] = mapped_column(String(255))

    def to_dict(self) -> dict:
        return {
            "id": self.id, "code": self.code, "name": self.name, "road_id": self.road_id,
            "altitude_m": float(self.altitude_m) if self.altitude_m is not None else None,
            "speed_ms": float(self.speed_ms) if self.speed_ms is not None else None,
            "distance_km": float(self.distance_km) if self.distance_km is not None else None,
            "est_duration_min": self.est_duration_min,
            "waypoint_count": self.waypoint_count, "kml_path": self.kml_path,
            "waypoints": json.loads(self.waypoints) if self.waypoints else None,
            "remark": self.remark,
        }
