"""巡检任务：CRUD + 状态机流转（含断点续飞 checkpoint）。

任务是数据联动的枢纽：路段、航线、设备、影像、视频检测、复核与工单都通过任务串起来。
"""
from datetime import date, datetime

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel
from sqlalchemy import desc, func
from sqlalchemy.orm import Session

from app.api.base import road_payloads, route_payloads
from app.api.pagination import page_params, page_payload
from app.core.deps import get_current_user, require_perm
from app.db import get_db
from app.models import (
    Assessment, Device, Detection, FlightRoute, Image, Road, Task, User, VideoInspectionJob,
    WorkOrder,
)
from app.services import video_inspection
from app.services.audit import write_audit
from app.services.state_machine import IllegalTransition, allowed_actions, assert_transition

router = APIRouter(prefix="/tasks", tags=["任务"])


def next_code(db: Session) -> str:
    today = datetime.now().strftime("%Y%m%d")
    seq = db.query(Task).filter(Task.code.like(f"T{today}%")).count() + 1
    return f"T{today}{seq:03d}"


class TaskIn(BaseModel):
    name: str
    description: str | None = None
    road_id: int | None = None
    route_id: int | None = None
    device_id: int | None = None
    operator_id: int | None = None
    planned_date: str | None = None
    total_waypoints: int | None = None


def _planned_date(value: str | None) -> date | None:
    """计划日期只接受 YYYY-MM-DD，避免把坏字符串直接写进 Date 列。"""
    text = (value or "").strip()
    if not text:
        return None
    try:
        return datetime.strptime(text, "%Y-%m-%d").date()
    except ValueError:
        raise HTTPException(400, "计划日期格式应为 YYYY-MM-DD") from None


class TransitionIn(BaseModel):
    action: str
    reason: str | None = None
    checkpoint_waypoint: int | None = None
    progress_percent: int | None = None


def _resolve_references(db: Session, body: TaskIn) -> dict:
    """校验并派生任务引用：航线决定路段与总航点数，禁止写入悬空外键。"""
    if not body.name.strip():
        raise HTTPException(400, "任务名称不能为空")
    route = None
    if body.route_id:
        route = db.get(FlightRoute, body.route_id)
        if not route:
            raise HTTPException(400, "关联航线不存在")
    road_id = body.road_id or (route.road_id if route else None)
    if road_id and not db.get(Road, road_id):
        raise HTTPException(400, "关联路段不存在")
    if body.device_id and not db.get(Device, body.device_id):
        raise HTTPException(400, "关联设备不存在")
    if body.operator_id and not db.get(User, body.operator_id):
        raise HTTPException(400, "关联飞手不存在")
    total = body.total_waypoints
    if total is None and route:
        total = route.waypoint_count or (route.waypoint_list() and len(route.waypoint_list()))
    if total is not None and not 0 <= total <= 500:
        raise HTTPException(400, "总航点数需在 0 到 500 之间")
    return {
        "name": body.name.strip(), "description": body.description,
        "road_id": road_id, "route_id": body.route_id, "device_id": body.device_id,
        "operator_id": body.operator_id, "planned_date": _planned_date(body.planned_date),
        "total_waypoints": total,
    }


def _task_payloads(db: Session, rows: list[Task]) -> list[dict]:
    from app.api.orders import cycle_statuses
    cycle_by_task = cycle_statuses(db, {row.id for row in rows})
    if not rows:
        return []
    road_ids = list({row.road_id for row in rows if row.road_id})
    route_ids = list({row.route_id for row in rows if row.route_id})
    device_ids = list({row.device_id for row in rows if row.device_id})
    operator_ids = list({row.operator_id for row in rows if row.operator_id})
    roads = {r.id: r for r in (db.query(Road).filter(Road.id.in_(road_ids)).all() if road_ids else [])}
    routes = {r.id: r for r in (db.query(FlightRoute).filter(FlightRoute.id.in_(route_ids)).all()
                                if route_ids else [])}
    devices = {d.id: d for d in (db.query(Device).filter(Device.id.in_(device_ids)).all()
                                 if device_ids else [])}
    operators = {u.id: u for u in (db.query(User).filter(User.id.in_(operator_ids)).all()
                                   if operator_ids else [])}
    detection_rows = db.query(Detection.task_id, func.count(Detection.id)).filter(
        Detection.task_id.in_([row.id for row in rows])
    ).group_by(Detection.task_id).all()
    detections = {int(key): int(count) for key, count in detection_rows}
    order_rows = db.query(Detection.task_id, WorkOrder.status).join(
        WorkOrder, WorkOrder.detection_id == Detection.id
    ).filter(Detection.task_id.in_([row.id for row in rows])).all()
    order_totals: dict[int, int] = {}
    order_open: dict[int, int] = {}
    for task_id, status in order_rows:
        key = int(task_id)
        order_totals[key] = order_totals.get(key, 0) + 1
        if status not in ("closed", "rejected"):
            order_open[key] = order_open.get(key, 0) + 1
    payloads = []
    for row in rows:
        payload = row.to_dict()
        route = routes.get(row.route_id)
        payload["road_name"] = roads[row.road_id].name if row.road_id in roads else None
        payload["route_name"] = route.name if route else None
        payload["route_waypoint_count"] = route.waypoint_count if route else None
        payload["device_name"] = devices[row.device_id].name if row.device_id in devices else None
        payload["device_code"] = devices[row.device_id].code if row.device_id in devices else None
        payload["operator_name"] = (
            (operators[row.operator_id].real_name or operators[row.operator_id].username)
            if row.operator_id in operators else None
        )
        payload["detection_count"] = detections.get(row.id, 0)
        order_count = order_totals.get(row.id, 0)
        open_order_count = order_open.get(row.id, 0)
        payload["order_count"] = order_count
        payload["open_order_count"] = open_order_count
        payload["cycle_status"] = cycle_by_task.get(row.id)
        payload["closed_loop"] = payload["cycle_status"] == "closed"
        payloads.append(payload)
    return payloads


def task_statistics(db: Session, task_id: int) -> dict:
    """任务维度的真实统计，空表返回 0，不做任何估算。"""
    review_rows = db.query(Detection.review_status, func.count(Detection.id)).filter(
        Detection.task_id == task_id, Detection.submission_status.in_(("legacy", "submitted"))
    ).group_by(Detection.review_status).all()
    not_submitted = db.query(Detection).filter(Detection.task_id == task_id,
        Detection.submission_status.in_(("draft", "returned"))).count()
    review = {str(status or "pending"): int(count) for status, count in review_rows}
    level_rows = db.query(Detection.level, func.count(Detection.id)).filter(
        Detection.task_id == task_id).group_by(Detection.level).all()
    levels = {str(level): 0 for level in (1, 2, 3, 4)}
    for level, count in level_rows:
        if level is not None:
            levels[str(int(level))] = int(count)
    detection_ids = [row[0] for row in db.query(Detection.id).filter(
        Detection.task_id == task_id).all()]
    assessment_count = db.query(func.count(Assessment.id)).filter(
        Assessment.detection_id.in_(detection_ids)).scalar() if detection_ids else 0
    order_rows = db.query(WorkOrder.status, func.count(WorkOrder.id)).filter(
        WorkOrder.detection_id.in_(detection_ids)).group_by(WorkOrder.status).all()\
        if detection_ids else []
    orders = {str(status): int(count) for status, count in order_rows}
    order_count = sum(orders.values())
    open_order_count = order_count - orders.get("closed", 0) - orders.get("rejected", 0)
    from app.api.orders import cycle_statuses
    cycle_status = cycle_statuses(db, {task_id}).get(task_id)
    return {
        "image_count": db.query(func.count(Image.id)).filter(Image.task_id == task_id).scalar() or 0,
        "detection_count": sum(review.values()) + not_submitted,
        "pending_review": review.get("pending", 0),
        "confirmed": review.get("confirmed", 0) + review.get("modified", 0),
        "rejected": review.get("rejected", 0) + review.get("false_positive", 0),
        "assessment_count": int(assessment_count or 0),
        "order_count": order_count,
        "open_order_count": open_order_count,
        "cycle_status": cycle_status,
        "closed_loop": cycle_status == "closed",
        "level_counts": levels,
    }


@router.get("")
def list_tasks(status: str = "", road_id: int | None = None, route_id: int | None = None,
               device_id: int | None = None, mine: bool = False,
               params=Depends(page_params), db: Session = Depends(get_db),
               user=Depends(get_current_user)):
    q = db.query(Task)
    if status:
        q = q.filter(Task.status == status)
    if road_id:
        q = q.filter(Task.road_id == road_id)
    if route_id:
        q = q.filter(Task.route_id == route_id)
    if device_id:
        q = q.filter(Task.device_id == device_id)
    if mine and user.role == "operator":
        q = q.filter(Task.operator_id == user.id)
    return page_payload(q.order_by(desc(Task.id)), params,
                        lambda rows: _task_payloads(db, rows), legacy_limit=500)


@router.get("/{pk}")
def get_task(pk: int, db: Session = Depends(get_db), _u=Depends(get_current_user)):
    t = db.get(Task, pk)
    if not t:
        raise HTTPException(404, "任务不存在")
    data = _task_payloads(db, [t])[0]
    data["images"] = [i.to_dict() for i in db.query(Image).filter(
        Image.task_id == pk).order_by(Image.id).all()]
    road = db.get(Road, t.road_id) if t.road_id else None
    route = db.get(FlightRoute, t.route_id) if t.route_id else None
    device = db.get(Device, t.device_id) if t.device_id else None
    data["road"] = road_payloads(db, [road])[0] if road else None
    data["route"] = route_payloads(db, [route])[0] if route else None
    data["device"] = device.to_dict() if device else None
    jobs = db.query(VideoInspectionJob).filter(VideoInspectionJob.task_id == pk)\
        .order_by(desc(VideoInspectionJob.id)).all()
    data["video_jobs"] = [video_inspection.job_payload(db, job) for job in jobs]
    data["stats"] = task_statistics(db, pk)
    return data


@router.post("")
def create_task(body: TaskIn, request: Request, db: Session = Depends(get_db),
                user=Depends(require_perm("task:write"))):
    t = Task(code=next_code(db), status="pending", **_resolve_references(db, body))
    if user.role == "operator" and not t.operator_id:
        t.operator_id = user.id
    db.add(t)
    write_audit(db, user, "task:create", t.code, body.model_dump(), request)
    return _task_payloads(db, [t])[0]


@router.put("/{pk}")
def update_task(pk: int, body: TaskIn, request: Request, db: Session = Depends(get_db),
                user=Depends(require_perm("task:write"))):
    t = db.get(Task, pk)
    if not t:
        raise HTTPException(404, "任务不存在")
    if t.status != "pending":
        raise HTTPException(400, "仅待执行状态的任务可修改")
    for k, v in _resolve_references(db, body).items():
        setattr(t, k, v)
    write_audit(db, user, "task:update", t.code, body.model_dump(), request)
    return _task_payloads(db, [t])[0]


@router.post("/{pk}/transition")
def transition(pk: int, body: TransitionIn, request: Request,
               db: Session = Depends(get_db), user=Depends(require_perm("task:write"))):
    """状态机流转：非法流转返回 409，异常终止/取消必须填原因。"""
    t = db.get(Task, pk)
    if not t:
        raise HTTPException(404, "任务不存在")
    try:
        nxt = assert_transition(t.status, body.action)
    except IllegalTransition as e:
        raise HTTPException(409, {"message": str(e), "current_status": e.status,
                                  "allowed_actions": e.allowed_actions}) from e

    if body.action in ("abort", "cancel") and not body.reason:
        raise HTTPException(400, f"执行 {body.action} 必须填写原因")
    if body.progress_percent is not None and not 0 <= body.progress_percent <= 100:
        raise HTTPException(400, "进度需在 0 到 100 之间")
    if body.checkpoint_waypoint is not None:
        total = t.total_waypoints
        if not t.total_waypoints and t.route_id:
            route = db.get(FlightRoute, t.route_id)
            total = route.waypoint_count if route else None
        if body.checkpoint_waypoint < 0:
            raise HTTPException(400, "断点航点不能为负")
        if total and body.checkpoint_waypoint > total:
            raise HTTPException(400, f"断点航点不能超过航线总航点数 {total}")

    now = datetime.now()
    previous = t.status
    values = {"status": nxt}
    if body.action == "start":
        values["started_at"] = now
        if not t.total_waypoints and t.route_id:
            route = db.get(FlightRoute, t.route_id)
            if route:
                values["total_waypoints"] = route.waypoint_count
    elif body.action == "pause":
        if body.checkpoint_waypoint is None:
            raise HTTPException(400, "暂停时必须填写断点航点，便于续飞")
        values["checkpoint_waypoint"] = body.checkpoint_waypoint
    elif body.action == "resume":
        if t.checkpoint_waypoint is None:
            raise HTTPException(400, "无断点航点，无法续飞")
    elif body.action in ("complete", "abort"):
        values["ended_at"] = now
        if body.action == "complete":
            values["progress_percent"] = 100
            values["checkpoint_waypoint"] = None
        else:
            values["abort_reason"] = body.reason
    elif body.action == "cancel":
        values["cancel_reason"] = body.reason

    if body.progress_percent is not None and body.action != "complete":
        values["progress_percent"] = body.progress_percent

    # 条件更新由数据库裁决并发：同一状态只允许一次流转成功。
    changed = db.query(Task).filter(Task.id == pk, Task.status == previous).update(
        values, synchronize_session=False)
    if changed != 1:
        db.rollback()
        current = db.query(Task.status).filter(Task.id == pk).scalar() or previous
        raise HTTPException(409, {
            "message": f"任务状态已被其他操作更新，当前状态 {current} 不允许执行 {body.action}",
            "current_status": current,
            "allowed_actions": allowed_actions(current),
        })

    if body.action in ("start", "complete", "abort") and t.device_id:
        dev = db.get(Device, t.device_id)
        if dev:
            dev.status = "flying" if body.action == "start" else "idle"
    write_audit(db, user, f"task:{body.action}", t.code,
                {"from": previous, "to": nxt, "reason": body.reason}, request)
    db.refresh(t)
    return _task_payloads(db, [t])[0]


@router.delete("/{pk}")
def delete_task(pk: int, request: Request, db: Session = Depends(get_db),
                user=Depends(require_perm("task:write"))):
    t = db.get(Task, pk)
    if not t:
        raise HTTPException(404, "任务不存在")
    if t.status != "pending":
        raise HTTPException(400, "仅待执行任务可删除")
    from app.models import ReviewSubmission, MaintenanceManual
    if db.query(MaintenanceManual.id).join(Detection, Detection.id == MaintenanceManual.detection_id).filter(Detection.task_id == pk).first():
        raise HTTPException(409, "已有养护手册的任务不能删除")
    if db.query(ReviewSubmission.id).filter_by(scope="task", scope_id=pk).first() or db.query(Detection.id).filter(
        Detection.task_id == pk, Detection.submission_status.in_(("submitted", "returned"))).first():
        raise HTTPException(409, "已有提交复核记录的任务不能删除")
    db.delete(t)
    write_audit(db, user, "task:delete", t.code, None, request)
    return {"ok": True}
