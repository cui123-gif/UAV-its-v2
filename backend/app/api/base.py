"""基础数据：路段 roads / 设备 devices / 航线 flight_routes。

GET 对所有角色开放（只读页面需要），写操作需 base:write 权限（admin/operator）。
"""
import json

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session

from app.core.deps import get_current_user, require_perm
from app.db import get_db
from app.models import Device, FlightRoute, Road, Task
from app.services.audit import write_audit
from pydantic import BaseModel

router = APIRouter()


class RoadIn(BaseModel):
    code: str
    name: str
    road_class: str | None = None
    start_stake: str | None = None
    end_stake: str | None = None
    length_km: float | None = None
    lane_count: int | None = None
    region: str | None = None
    status: str = "in_use"
    remark: str | None = None


class DeviceIn(BaseModel):
    code: str
    name: str
    model: str | None = None
    sn: str | None = None
    status: str = "idle"
    max_endurance_min: int | None = None
    remark: str | None = None


class RouteIn(BaseModel):
    code: str
    name: str
    road_id: int | None = None
    altitude_m: float | None = None
    speed_ms: float | None = None
    distance_km: float | None = None
    est_duration_min: int | None = None
    waypoint_count: int | None = None
    waypoints: list | None = None
    kml_path: str | None = None
    remark: str | None = None


def _route_payload(body: RouteIn) -> dict:
    """waypoints 以 JSON 文本落库，其余字段原样透传。"""
    data = body.model_dump()
    points = data.get("waypoints")
    data["waypoints"] = json.dumps(points, ensure_ascii=False) if points else None
    return data


def _get_or_404(db, model, pk):
    obj = db.get(model, pk)
    if not obj:
        raise HTTPException(404, "记录不存在")
    return obj


# ---------------- roads ----------------
roads = APIRouter(prefix="/roads", tags=["路段"])


@roads.get("")
def list_roads(db: Session = Depends(get_db), _u=Depends(get_current_user)):
    return [r.to_dict() for r in db.query(Road).order_by(Road.id).all()]


@roads.post("")
def create_road(body: RoadIn, request: Request, db: Session = Depends(get_db),
                user=Depends(require_perm("base:write"))):
    if db.query(Road).filter(Road.code == body.code).first():
        raise HTTPException(409, "路段编号已存在")
    r = Road(**body.model_dump())
    db.add(r)
    db.commit()
    db.refresh(r)
    write_audit(db, user, "road:create", r.code, body.model_dump(), request)
    return r.to_dict()


@roads.put("/{pk}")
def update_road(pk: int, body: RoadIn, request: Request, db: Session = Depends(get_db),
                user=Depends(require_perm("base:write"))):
    r = _get_or_404(db, Road, pk)
    for k, v in body.model_dump().items():
        setattr(r, k, v)
    db.commit()
    write_audit(db, user, "road:update", r.code, body.model_dump(), request)
    return r.to_dict()


@roads.delete("/{pk}")
def delete_road(pk: int, request: Request, db: Session = Depends(get_db),
                user=Depends(require_perm("base:write"))):
    r = _get_or_404(db, Road, pk)
    db.delete(r)
    db.commit()
    write_audit(db, user, "road:delete", r.code, None, request)
    return {"ok": True}


# ---------------- devices ----------------
devices = APIRouter(prefix="/devices", tags=["设备"])


@devices.get("")
def list_devices(db: Session = Depends(get_db), _u=Depends(get_current_user)):
    return [d.to_dict() for d in db.query(Device).order_by(Device.id).all()]


@devices.post("")
def create_device(body: DeviceIn, request: Request, db: Session = Depends(get_db),
                  user=Depends(require_perm("base:write"))):
    if db.query(Device).filter(Device.code == body.code).first():
        raise HTTPException(409, "设备编号已存在")
    d = Device(**body.model_dump())
    db.add(d)
    db.commit()
    db.refresh(d)
    write_audit(db, user, "device:create", d.code, body.model_dump(), request)
    return d.to_dict()


@devices.put("/{pk}")
def update_device(pk: int, body: DeviceIn, request: Request, db: Session = Depends(get_db),
                  user=Depends(require_perm("base:write"))):
    d = _get_or_404(db, Device, pk)
    for k, v in body.model_dump().items():
        setattr(d, k, v)
    db.commit()
    write_audit(db, user, "device:update", d.code, body.model_dump(), request)
    return d.to_dict()


@devices.delete("/{pk}")
def delete_device(pk: int, request: Request, db: Session = Depends(get_db),
                  user=Depends(require_perm("base:write"))):
    d = _get_or_404(db, Device, pk)
    db.delete(d)
    db.commit()
    write_audit(db, user, "device:delete", d.code, None, request)
    return {"ok": True}


# ---------------- flight routes ----------------
routes = APIRouter(prefix="/routes", tags=["航线"])


@routes.get("")
def list_routes(road_id: int | None = None, db: Session = Depends(get_db),
                _u=Depends(get_current_user)):
    q = db.query(FlightRoute)
    if road_id:
        q = q.filter(FlightRoute.road_id == road_id)
    return [r.to_dict() for r in q.order_by(FlightRoute.id).all()]


@routes.post("")
def create_route(body: RouteIn, request: Request, db: Session = Depends(get_db),
                 user=Depends(require_perm("base:write"))):
    if db.query(FlightRoute).filter(FlightRoute.code == body.code).first():
        raise HTTPException(409, "航线编号已存在")
    r = FlightRoute(**_route_payload(body))
    db.add(r)
    db.commit()
    db.refresh(r)
    write_audit(db, user, "route:create", r.code, body.model_dump(), request)
    return r.to_dict()


@routes.put("/{pk}")
def update_route(pk: int, body: RouteIn, request: Request, db: Session = Depends(get_db),
                 user=Depends(require_perm("base:write"))):
    r = _get_or_404(db, FlightRoute, pk)
    for k, v in _route_payload(body).items():
        setattr(r, k, v)
    db.commit()
    write_audit(db, user, "route:update", r.code, body.model_dump(), request)
    return r.to_dict()


@routes.delete("/{pk}")
def delete_route(pk: int, request: Request, db: Session = Depends(get_db),
                 user=Depends(require_perm("base:write"))):
    r = _get_or_404(db, FlightRoute, pk)
    if db.query(Task).filter(Task.route_id == pk).first():
        raise HTTPException(409, "该航线已被任务引用，不能删除")
    db.delete(r)
    db.commit()
    write_audit(db, user, "route:delete", r.code, None, request)
    return {"ok": True}


router.include_router(roads)
router.include_router(devices)
router.include_router(routes)
