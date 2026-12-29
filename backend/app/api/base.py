"""基础数据：路段 roads / 设备 devices / 航线 flight_routes。

GET 对所有角色开放（只读页面需要），写操作需 base:write 权限（admin/operator）。
航线支持地图规划的有序航点：里程、航点数与预计航时全部由航点几何派生，不接受手工伪造。
"""
import json
from datetime import date
from urllib.parse import quote

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import Response
from sqlalchemy import desc, func
from sqlalchemy.orm import Session

from app.api.pagination import page_params, page_payload
from app.core.deps import get_current_user, require_perm
from app.db import get_db
from app.models import Device, FlightRoute, Road, Task
from app.services import geo
from app.services.audit import write_audit
from pydantic import BaseModel, Field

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
    geometry: dict | None = None
    status: str = "in_use"
    remark: str | None = None


class DeviceIn(BaseModel):
    code: str
    name: str
    model: str | None = None
    manufacturer: str | None = None
    sn: str | None = None
    payload: str | None = None
    firmware_version: str | None = None
    keeper: str | None = None
    status: str = "idle"
    max_endurance_min: int | None = Field(default=None, ge=1)
    last_maintain_at: date | None = None
    maintenance_cycle_days: int | None = Field(default=None, ge=1)
    remark: str | None = None


class WaypointIn(BaseModel):
    lat: float | None = None
    lng: float | None = None
    alt_m: float | None = None
    action: str | None = None
    dwell_s: int | None = None
    note: str | None = None


class RouteIn(BaseModel):
    code: str
    name: str
    road_id: int | None = None
    altitude_m: float | None = None
    speed_ms: float | None = None
    distance_km: float | None = None
    est_duration_min: int | None = None
    waypoint_count: int | None = None
    kml_path: str | None = None
    waypoints: list[WaypointIn] | None = None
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


def _geo_error(action):
    """把几何校验失败统一转成 400，让前端能直接展示中文原因。"""
    try:
        return action()
    except geo.GeoError as exc:
        raise HTTPException(400, str(exc)) from exc


def _counts_by_fk(db, model, column, ids: list[int]) -> dict[int, int]:
    if not ids:
        return {}
    rows = db.query(column, func.count(model.id)).filter(column.in_(ids)).group_by(column).all()
    return {int(key): int(count) for key, count in rows if key is not None}


# ---------------- roads ----------------
roads = APIRouter(prefix="/roads", tags=["路段"])

ROAD_STATUSES = ("in_use", "disabled")


def _road_values(body: RoadIn) -> dict:
    if body.status not in ROAD_STATUSES:
        raise HTTPException(400, f"路段状态仅支持 {'/'.join(ROAD_STATUSES)}")
    geometry = _geo_error(lambda: geo.clean_geometry(body.geometry))
    values = {
        "code": body.code.strip(), "name": body.name.strip(),
        "road_class": body.road_class, "start_stake": body.start_stake,
        "end_stake": body.end_stake, "lane_count": body.lane_count,
        "region": body.region, "status": body.status, "remark": body.remark,
        "geometry": json.dumps(geometry, ensure_ascii=False) if geometry else None,
        "length_km": body.length_km,
    }
    if geometry and values["length_km"] is None:
        # 未提供实测里程时按几何折线推算，避免地图上有形无长
        values["length_km"] = round(geo.route_length_km(geo.geometry_to_waypoints(geometry)), 2)
    return values


def road_payloads(db: Session, rows: list[Road]) -> list[dict]:
    ids = [row.id for row in rows]
    route_counts = _counts_by_fk(db, FlightRoute, FlightRoute.road_id, ids)
    task_counts = _counts_by_fk(db, Task, Task.road_id, ids)
    payloads = []
    for row in rows:
        payload = row.to_dict()
        payload["route_count"] = route_counts.get(row.id, 0)
        payload["task_count"] = task_counts.get(row.id, 0)
        payloads.append(payload)
    return payloads


@roads.get("")
def list_roads(region: str = "", params=Depends(page_params),
               db: Session = Depends(get_db), _u=Depends(get_current_user)):
    query = db.query(Road)
    if region:
        query = query.filter(Road.region == region)
    return page_payload(query.order_by(Road.id), params,
                        lambda rows: road_payloads(db, rows))


@roads.get("/{pk}")
def get_road(pk: int, db: Session = Depends(get_db), _u=Depends(get_current_user)):
    return road_payloads(db, [_get_or_404(db, Road, pk)])[0]


@roads.post("")
def create_road(body: RoadIn, request: Request, db: Session = Depends(get_db),
                user=Depends(require_perm("base:write"))):
    if db.query(Road).filter(Road.code == body.code.strip()).first():
        raise HTTPException(409, "路段编号已存在")
    r = Road(**_road_values(body))
    db.add(r)
    db.commit()
    db.refresh(r)
    write_audit(db, user, "road:create", r.code, body.model_dump(), request)
    return road_payloads(db, [r])[0]


@roads.put("/{pk}")
def update_road(pk: int, body: RoadIn, request: Request, db: Session = Depends(get_db),
                user=Depends(require_perm("base:write"))):
    r = _get_or_404(db, Road, pk)
    values = _road_values(body)
    if db.query(Road).filter(Road.code == values["code"], Road.id != pk).first():
        raise HTTPException(409, "路段编号已存在")
    for key, value in values.items():
        setattr(r, key, value)
    db.commit()
    write_audit(db, user, "road:update", r.code, body.model_dump(), request)
    return road_payloads(db, [r])[0]


@roads.delete("/{pk}")
def delete_road(pk: int, request: Request, db: Session = Depends(get_db),
                user=Depends(require_perm("base:write"))):
    r = _get_or_404(db, Road, pk)
    routes = db.query(FlightRoute).filter(FlightRoute.road_id == pk).count()
    tasks = db.query(Task).filter(Task.road_id == pk).count()
    if routes or tasks:
        parts = []
        if routes:
            parts.append(f"{routes} 条航线")
        if tasks:
            parts.append(f"{tasks} 个任务")
        raise HTTPException(409, f"该路段已被{'、'.join(parts)}引用，不能删除")
    db.delete(r)
    db.commit()
    write_audit(db, user, "road:delete", r.code, None, request)
    return {"ok": True}


# ---------------- devices ----------------
devices = APIRouter(prefix="/devices", tags=["设备"])


def _device_payloads(db: Session, rows: list[Device]) -> list[dict]:
    task_counts = _counts_by_fk(db, Task, Task.device_id, [row.id for row in rows])
    payloads = []
    for row in rows:
        payload = row.to_dict()
        payload["task_count"] = task_counts.get(row.id, 0)
        payloads.append(payload)
    return payloads


@devices.get("")
def list_devices(params=Depends(page_params), db: Session = Depends(get_db),
                 _u=Depends(get_current_user)):
    query = db.query(Device).order_by(Device.id)
    return page_payload(query, params, lambda rows: _device_payloads(db, rows))


@devices.post("")
def create_device(body: DeviceIn, request: Request, db: Session = Depends(get_db),
                  user=Depends(require_perm("base:write"))):
    if db.query(Device).filter(Device.code == body.code).first():
        raise HTTPException(409, "设备编号已存在")
    d = Device(**body.model_dump())
    db.add(d)
    db.commit()
    db.refresh(d)
    write_audit(db, user, "device:create", d.code, body.model_dump(mode="json"), request)
    return d.to_dict()


@devices.put("/{pk}")
def update_device(pk: int, body: DeviceIn, request: Request, db: Session = Depends(get_db),
                  user=Depends(require_perm("base:write"))):
    d = _get_or_404(db, Device, pk)
    for k, v in body.model_dump().items():
        setattr(d, k, v)
    db.commit()
    write_audit(db, user, "device:update", d.code, body.model_dump(mode="json"), request)
    return d.to_dict()


@devices.delete("/{pk}")
def delete_device(pk: int, request: Request, db: Session = Depends(get_db),
                  user=Depends(require_perm("base:write"))):
    d = _get_or_404(db, Device, pk)
    if db.query(Task).filter(Task.device_id == pk).first():
        raise HTTPException(409, "该设备已被巡检任务引用，不能删除")
    db.delete(d)
    db.commit()
    write_audit(db, user, "device:delete", d.code, None, request)
    return {"ok": True}


# ---------------- flight routes ----------------
routes = APIRouter(prefix="/routes", tags=["航线"])

MAX_SPEED_MS = 30.0


def _clean_route_waypoints(body: RouteIn) -> list[dict] | None:
    """None=未提交航点字段（保留既有规划）；[]=显式清空；否则逐点校验并补齐派生字段。"""
    if body.waypoints is None:
        return None
    if not body.waypoints:
        return []
    return _geo_error(lambda: geo.annotate_waypoints(geo.clean_waypoints(
        [point.model_dump() for point in body.waypoints],
        default_altitude_m=body.altitude_m,
    )))


def _route_values(db: Session, body: RouteIn) -> dict:
    code, name = body.code.strip(), body.name.strip()
    if not code:
        raise HTTPException(400, "航线编号不能为空")
    if not name:
        raise HTTPException(400, "航线名称不能为空")
    if body.road_id and not db.get(Road, body.road_id):
        raise HTTPException(400, "关联路段不存在")
    if body.altitude_m is not None and not 0 <= body.altitude_m <= geo.MAX_ALTITUDE_M:
        raise HTTPException(400, f"飞行高度需在 0 到 {geo.MAX_ALTITUDE_M:g} 米之间")
    if body.speed_ms is not None and not 0 < body.speed_ms <= MAX_SPEED_MS:
        raise HTTPException(400, f"巡航速度需在 0 到 {MAX_SPEED_MS:g} m/s 之间")
    values = {
        "code": code, "name": name, "road_id": body.road_id,
        "altitude_m": body.altitude_m, "speed_ms": body.speed_ms,
        "kml_path": body.kml_path, "remark": body.remark,
    }
    waypoints = _clean_route_waypoints(body)
    if waypoints is None:
        # 台账编辑不改航点：只有显式提交的里程/航时才覆盖，派生值保持与航点一致
        for key in ("distance_km", "est_duration_min"):
            if key in body.model_fields_set:
                values[key] = getattr(body, key)
        return values
    if not waypoints:
        values.update({"waypoints": None, "waypoint_count": None,
                       "distance_km": None, "est_duration_min": None})
        return values
    metrics = geo.derive_metrics(waypoints, body.speed_ms)
    values.update({
        "waypoints": json.dumps(waypoints, ensure_ascii=False),
        "waypoint_count": metrics["waypoint_count"],
        "distance_km": metrics["distance_km"],
        "est_duration_min": metrics["est_duration_min"] if metrics["est_duration_min"] is not None
        else body.est_duration_min,
    })
    return values


def route_payloads(db: Session, rows: list[FlightRoute]) -> list[dict]:
    ids = [row.id for row in rows]
    road_ids = list({row.road_id for row in rows if row.road_id})
    roads_by_id = {
        road.id: road
        for road in (db.query(Road).filter(Road.id.in_(road_ids)).all() if road_ids else [])
    }
    task_counts = _counts_by_fk(db, Task, Task.route_id, ids)
    payloads = []
    for row in rows:
        payload = row.to_dict()
        road = roads_by_id.get(row.road_id)
        payload["road_name"] = road.name if road else None
        payload["road_code"] = road.code if road else None
        payload["task_count"] = task_counts.get(row.id, 0)
        payloads.append(payload)
    return payloads


@routes.get("")
def list_routes(road_id: int | None = None, params=Depends(page_params),
                db: Session = Depends(get_db), _u=Depends(get_current_user)):
    query = db.query(FlightRoute)
    if road_id:
        query = query.filter(FlightRoute.road_id == road_id)
    return page_payload(query.order_by(FlightRoute.id), params,
                        lambda rows: route_payloads(db, rows))


@routes.get("/{pk}")
def get_route(pk: int, db: Session = Depends(get_db), _u=Depends(get_current_user)):
    route = _get_or_404(db, FlightRoute, pk)
    payload = route_payloads(db, [route])[0]
    payload["tasks"] = [{
        "id": task.id, "code": task.code, "name": task.name, "status": task.status,
        "progress_percent": task.progress_percent,
        "planned_date": str(task.planned_date) if task.planned_date else None,
    } for task in db.query(Task).filter(Task.route_id == pk).order_by(desc(Task.id)).limit(200).all()]
    return payload


@routes.get("/{pk}/kml")
def export_route_kml(pk: int, db: Session = Depends(get_db), _u=Depends(get_current_user)):
    """导出真实航点的 KML，供航线软件导入。"""
    route = _get_or_404(db, FlightRoute, pk)
    waypoints = route.waypoint_list()
    if not waypoints:
        raise HTTPException(409, "该航线尚未规划航点，无法导出 KML")
    kml = _geo_error(lambda: geo.build_kml(
        route.name, route.code, waypoints,
        default_altitude_m=float(route.altitude_m) if route.altitude_m is not None else None,
    ))
    filename = quote(f"route-{route.code}.kml")
    return Response(
        content=kml, media_type="application/vnd.google-earth.kml+xml",
        headers={"Content-Disposition": f"attachment; filename=\"route-{route.id}.kml\"; "
                                        f"filename*=UTF-8''{filename}"},
    )


@routes.post("")
def create_route(body: RouteIn, request: Request, db: Session = Depends(get_db),
                 user=Depends(require_perm("base:write"))):
    values = _route_values(db, body)
    if db.query(FlightRoute).filter(FlightRoute.code == values["code"]).first():
        raise HTTPException(409, "航线编号已存在")
    r = FlightRoute(**values)
    db.add(r)
    db.commit()
    db.refresh(r)
    write_audit(db, user, "route:create", r.code,
                {"code": values["code"], "waypoint_count": values.get("waypoint_count")}, request)
    return route_payloads(db, [r])[0]


@routes.put("/{pk}")
def update_route(pk: int, body: RouteIn, request: Request, db: Session = Depends(get_db),
                 user=Depends(require_perm("base:write"))):
    r = _get_or_404(db, FlightRoute, pk)
    values = _route_values(db, body)
    if body.waypoints is None:
        existing_waypoints = r.waypoint_list()
        if existing_waypoints:
            # 航点未修改但速度可能已变；持久化指标须与返回的派生指标一致。
            values.update(geo.derive_metrics(existing_waypoints, body.speed_ms))
    if db.query(FlightRoute).filter(FlightRoute.code == values["code"], FlightRoute.id != pk).first():
        raise HTTPException(409, "航线编号已存在")
    for key, value in values.items():
        setattr(r, key, value)
    db.commit()
    write_audit(db, user, "route:update", r.code,
                {"code": values["code"], "waypoint_count": values.get("waypoint_count")}, request)
    return route_payloads(db, [r])[0]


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
