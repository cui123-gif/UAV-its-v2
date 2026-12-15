"""养护工单：创建 -> 审批 -> 派发 -> 处理 -> 完工 -> 关闭，全流程时间线可追溯。"""
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel
from sqlalchemy import desc
from sqlalchemy.orm import Session

from app.core.deps import get_current_user, require_perm
from app.db import get_db
from app.models import Detection, OrderEvent, User, WorkOrder
from app.services.audit import write_audit
from app.services.video_inspection import ProtectedVideoResultsError, lock_detection_for_downstream

router = APIRouter(prefix="/orders", tags=["工单"])

STATUS_FLOW = {
    "pending": ["approved", "rejected"],
    "approved": ["dispatched", "rejected"],
    "dispatched": ["processing"],
    "processing": ["done"],
    "done": ["closed"],
    "closed": [],
    "rejected": [],
}


def next_code(db: Session) -> str:
    today = datetime.now().strftime("%Y%m%d")
    seq = db.query(WorkOrder).filter(WorkOrder.code.like(f"WO{today}%")).count() + 1
    return f"WO{today}{seq:03d}"


class OrderIn(BaseModel):
    title: str
    detection_id: int | None = None
    priority: str = "normal"
    assignee_unit: str | None = None
    deadline: str | None = None
    est_cost: float | None = None


class ActionIn(BaseModel):
    action: str
    note: str | None = None
    assignee_id: int | None = None
    actual_cost: float | None = None


@router.get("")
def list_orders(status: str = "", overdue: bool = False, db: Session = Depends(get_db),
                _u=Depends(get_current_user)):
    q = db.query(WorkOrder)
    if status:
        q = q.filter(WorkOrder.status == status)
    if overdue:
        q = q.filter(WorkOrder.deadline < datetime.now().date(),
                     WorkOrder.status.notin_(["closed", "done"]))
    return [o.to_dict() for o in q.order_by(desc(WorkOrder.id)).limit(300).all()]


@router.get("/{pk}")
def get_order(pk: int, db: Session = Depends(get_db), _u=Depends(get_current_user)):
    o = db.get(WorkOrder, pk)
    if not o:
        raise HTTPException(404, "工单不存在")
    data = o.to_dict()
    events = db.query(OrderEvent).filter(OrderEvent.order_id == pk)\
        .order_by(OrderEvent.id).all()
    data["events"] = [e.to_dict() for e in events]
    return data


@router.post("")
def create_order(body: OrderIn, request: Request, db: Session = Depends(get_db),
                 user=Depends(require_perm("order:manage"))):
    if body.detection_id:
        try:
            detection = lock_detection_for_downstream(db, body.detection_id)
        except ProtectedVideoResultsError as exc:
            raise HTTPException(409, str(exc)) from exc
        if not detection:
            raise HTTPException(404, "检测结果不存在")
    data = body.model_dump()
    if data.get("deadline"):
        try:
            data["deadline"] = datetime.strptime(str(data["deadline"])[:10], "%Y-%m-%d").date()
        except (ValueError, TypeError):
            data["deadline"] = None
    o = WorkOrder(code=next_code(db), status="pending", creator_id=user.id, **data)
    db.add(o)
    db.flush()
    db.add(OrderEvent(order_id=o.id, event="created", actor_id=user.id,
                      actor_name=user.real_name or user.username, note="工单创建",
                      created_at=datetime.now()))
    db.commit()
    write_audit(db, user, "order:create", o.code, body.model_dump(), request)
    return o.to_dict()


@router.post("/{pk}/action")
def order_action(pk: int, body: ActionIn, request: Request, db: Session = Depends(get_db),
                 user=Depends(get_current_user)):
    o = db.get(WorkOrder, pk)
    if not o:
        raise HTTPException(404, "工单不存在")
    allowed = STATUS_FLOW.get(o.status, [])
    if body.action not in allowed:
        raise HTTPException(422, f"工单当前状态 {o.status} 不能执行 {body.action}"
                                 f"（允许：{allowed or '无'}）")

    # 权限：审批/派发/关闭属决策；进度回填属执行方
    if body.action in ("approved", "rejected", "dispatched", "closed") \
            and "order:manage" not in _perms_of(user):
        raise HTTPException(403, "仅管养决策人员可执行该操作")
    if body.action in ("processing", "done") and \
            not (_perms_of(user) & {"order:manage", "order:progress"}):
        raise HTTPException(403, "无工单进度操作权限")

    o.status = body.action
    if body.assignee_id:
        o.assignee_id = body.assignee_id
        au = db.get(User, body.assignee_id)
        o.assignee_unit = o.assignee_unit or (au.org if au else None)
    if body.actual_cost is not None:
        o.actual_cost = body.actual_cost
    if body.action == "done":
        o.finish_note = body.note
    db.add(OrderEvent(order_id=o.id, event=body.action, actor_id=user.id,
                      actor_name=user.real_name or user.username, note=body.note,
                      created_at=datetime.now()))
    db.commit()
    write_audit(db, user, f"order:{body.action}", o.code, {"note": body.note}, request)
    return o.to_dict()


@router.delete("/{pk}")
def delete_order(pk: int, request: Request, db: Session = Depends(get_db),
                 user=Depends(require_perm("order:manage"))):
    o = db.get(WorkOrder, pk)
    if not o:
        raise HTTPException(404, "工单不存在")
    if o.status != "pending":
        raise HTTPException(400, "仅待审批工单可删除")
    db.delete(o)
    db.commit()
    write_audit(db, user, "order:delete", o.code, None, request)
    return {"ok": True}


def _perms_of(user) -> set:
    from app.core.constants import ROLE_PERMS
    return ROLE_PERMS.get(user.role, set())
