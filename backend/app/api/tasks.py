"""巡检任务：CRUD + 状态机流转（含断点续飞 checkpoint）。"""
from datetime import date, datetime

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel
from sqlalchemy import desc
from sqlalchemy.orm import Session

from app.core.deps import get_current_user, require_perm
from app.db import get_db
from app.models import Device, FlightRoute, Image, Task, User
from app.services.audit import write_audit
from app.services.state_machine import IllegalTransition, assert_transition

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


class TransitionIn(BaseModel):
    action: str
    reason: str | None = None
    checkpoint_waypoint: int | None = None
    progress_percent: int | None = None


def parse_planned_date(value: str | None) -> date | None:
    """前端提交 YYYY-MM-DD 字符串；数据库列为 Date，需转成 date 对象。"""
    if not value:
        return None
    try:
        return datetime.strptime(str(value)[:10], "%Y-%m-%d").date()
    except (ValueError, TypeError):
        return None


@router.get("")
def list_tasks(status: str = "", road_id: int | None = None, mine: bool = False,
               db: Session = Depends(get_db), user=Depends(get_current_user)):
    q = db.query(Task)
    if status:
        q = q.filter(Task.status == status)
    if road_id:
        q = q.filter(Task.road_id == road_id)
    if mine and user.role == "operator":
        q = q.filter(Task.operator_id == user.id)
    rows = q.order_by(desc(Task.id)).limit(500).all()
    return [t.to_dict() for t in rows]


@router.get("/{pk}")
def get_task(pk: int, db: Session = Depends(get_db), _u=Depends(get_current_user)):
    t = db.get(Task, pk)
    if not t:
        raise HTTPException(404, "任务不存在")
    data = t.to_dict()
    data["images"] = [i.to_dict() for i in db.query(Image).filter(
        Image.task_id == pk).order_by(Image.id).all()]
    return data


@router.post("")
def create_task(body: TaskIn, request: Request, db: Session = Depends(get_db),
                user=Depends(require_perm("task:write"))):
    data = body.model_dump()
    data["planned_date"] = parse_planned_date(data.get("planned_date"))
    t = Task(code=next_code(db), status="pending", **data)
    if user.role == "operator" and not t.operator_id:
        t.operator_id = user.id
    db.add(t)
    db.commit()
    db.refresh(t)
    write_audit(db, user, "task:create", t.code, body.model_dump(), request)
    return t.to_dict()


@router.put("/{pk}")
def update_task(pk: int, body: TaskIn, request: Request, db: Session = Depends(get_db),
                user=Depends(require_perm("task:write"))):
    t = db.get(Task, pk)
    if not t:
        raise HTTPException(404, "任务不存在")
    if t.status != "pending":
        raise HTTPException(400, "仅待执行状态的任务可修改")
    data = body.model_dump()
    data["planned_date"] = parse_planned_date(data.get("planned_date"))
    for k, v in data.items():
        setattr(t, k, v)
    db.commit()
    write_audit(db, user, "task:update", t.code, body.model_dump(), request)
    return t.to_dict()


@router.post("/{pk}/transition")
def transition(pk: int, body: TransitionIn, request: Request,
               db: Session = Depends(get_db), user=Depends(require_perm("task:write"))):
    """状态机流转：非法流转返回 422，异常终止/取消必须填原因。"""
    t = db.get(Task, pk)
    if not t:
        raise HTTPException(404, "任务不存在")
    try:
        nxt = assert_transition(t.status, body.action)
    except IllegalTransition as e:
        raise HTTPException(422, str(e))

    if body.action in ("abort", "cancel") and not body.reason:
        raise HTTPException(400, f"执行 {body.action} 必须填写原因")

    now = datetime.now()
    t.status = nxt
    if body.action == "start":
        t.started_at = now
        if t.device_id:
            dev = db.get(Device, t.device_id)
            if dev:
                dev.status = "flying"
    elif body.action == "pause":
        t.checkpoint_waypoint = body.checkpoint_waypoint
    elif body.action == "resume":
        if t.checkpoint_waypoint is None:
            raise HTTPException(400, "无断点航点，无法续飞")
    elif body.action in ("complete", "abort"):
        t.ended_at = now
        if body.action == "complete":
            t.progress_percent = 100
            t.checkpoint_waypoint = None
        else:
            t.abort_reason = body.reason
        if t.device_id:
            dev = db.get(Device, t.device_id)
            if dev:
                dev.status = "idle"
    elif body.action == "cancel":
        t.cancel_reason = body.reason

    if body.progress_percent is not None:
        t.progress_percent = body.progress_percent
    db.commit()
    write_audit(db, user, f"task:{body.action}", t.code,
                {"from": t.status, "to": nxt, "reason": body.reason}, request)
    return t.to_dict()


@router.delete("/{pk}")
def delete_task(pk: int, request: Request, db: Session = Depends(get_db),
                user=Depends(require_perm("task:write"))):
    t = db.get(Task, pk)
    if not t:
        raise HTTPException(404, "任务不存在")
    if t.status != "pending":
        raise HTTPException(400, "仅待执行任务可删除")
    db.delete(t)
    db.commit()
    write_audit(db, user, "task:delete", t.code, None, request)
    return {"ok": True}
