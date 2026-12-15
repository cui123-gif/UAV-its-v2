"""养护工单：创建 -> 审批 -> 派发 -> 处理 -> 完工 -> 关闭，全流程时间线可追溯。

工单向上关联检测与评估（进而关联任务/路段/航线与视频帧），向下记录事件时间线。
"""
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel
from sqlalchemy import desc
from sqlalchemy.orm import Session

from app.api.detections import detection_payloads
from app.api.pagination import page_params, page_payload
from app.core.deps import get_current_user, require_perm
from app.db import get_db
from app.models import Assessment, Detection, OrderEvent, Task, User, WorkOrder
from app.services.audit import write_audit
from app.services.params import threshold as param_threshold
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
ORDER_PRIORITIES = ("urgent", "high", "normal", "low")


def next_code(db: Session) -> str:
    today = datetime.now().strftime("%Y%m%d")
    seq = db.query(WorkOrder).filter(WorkOrder.code.like(f"WO{today}%")).count() + 1
    return f"WO{today}{seq:03d}"


class OrderIn(BaseModel):
    title: str
    detection_id: int | None = None
    assessment_id: int | None = None
    priority: str = "normal"
    assignee_unit: str | None = None
    deadline: str | None = None
    est_cost: float | None = None


class ActionIn(BaseModel):
    action: str
    note: str | None = None
    assignee_id: int | None = None
    actual_cost: float | None = None


def _deadline_of(value: str | None):
    if not value:
        return None
    try:
        return datetime.strptime(value.strip(), "%Y-%m-%d").date()
    except ValueError as exc:
        raise HTTPException(400, "完工期限格式应为 YYYY-MM-DD") from exc


def _link_ids(db: Session, body: OrderIn) -> dict:
    """校验检测/评估双向一致，并互相回填缺失的外键。"""
    detection_id = body.detection_id
    assessment_id = body.assessment_id
    if not detection_id and not assessment_id:
        raise HTTPException(400, "工单必须关联检测记录")
    if assessment_id:
        assessment = db.get(Assessment, assessment_id)
        if not assessment:
            raise HTTPException(400, "关联评估不存在")
        if detection_id and assessment.detection_id != detection_id:
            raise HTTPException(400, "所选评估不属于该检测结果")
        detection_id = detection_id or assessment.detection_id
    if detection_id:
        try:
            detection = lock_detection_for_downstream(db, detection_id)
        except ProtectedVideoResultsError as exc:
            raise HTTPException(409, str(exc)) from exc
        if not detection:
            raise HTTPException(404, "检测结果不存在")
        _require_review(db, detection)
        if not assessment_id:
            linked = db.query(Assessment).filter(
                Assessment.detection_id == detection_id).order_by(desc(Assessment.id)).first()
            assessment_id = linked.id if linked else None
    return {"detection_id": detection_id, "assessment_id": assessment_id}


def _require_review(db: Session, detection: Detection) -> None:
    """系统参数 level_review_required：达到该等级的高危病害必须先完成人工复核才能建单。"""
    threshold = param_threshold(db, "level_review_required", 3)
    if detection.level is None or int(detection.level) < threshold:
        return
    if detection.review_status != "pending":
        return
    raise HTTPException(409, {
        "message": f"{detection.level} 级病害需先完成人工复核才能建单"
                   f"（系统参数 level_review_required={threshold}）",
        "threshold": threshold, "level": int(detection.level),
        "review_status": detection.review_status,
    })


def _order_values(db: Session, body: OrderIn) -> dict:
    if not body.title.strip():
        raise HTTPException(400, "工单标题不能为空")
    if body.priority not in ORDER_PRIORITIES:
        raise HTTPException(400, f"优先级需为 {'/'.join(ORDER_PRIORITIES)} 之一")
    if body.est_cost is not None and body.est_cost < 0:
        raise HTTPException(400, "预估费用不能为负")
    return {
        "title": body.title.strip(), "priority": body.priority,
        "assignee_unit": body.assignee_unit, "deadline": _deadline_of(body.deadline),
        "est_cost": body.est_cost, **_link_ids(db, body),
    }


def order_payloads(db: Session, rows: list[WorkOrder]) -> list[dict]:
    """工单负载：补全派单人、病害位置（任务/路段/航线/视频帧）与评估等级。"""
    if not rows:
        return []
    payloads = [row.to_dict() for row in rows]
    user_ids = {row.creator_id for row in rows if row.creator_id} | {
        row.assignee_id for row in rows if row.assignee_id}
    users = {u.id: u for u in (db.query(User).filter(User.id.in_(user_ids)).all()
                               if user_ids else [])}
    detection_ids = [row.detection_id for row in rows if row.detection_id]
    detections = {item["id"]: item for item in detection_payloads(
        db, db.query(Detection).filter(Detection.id.in_(detection_ids)).all())}\
        if detection_ids else {}
    assessment_ids = [row.assessment_id for row in rows if row.assessment_id]
    assessments = {a.id: a for a in (db.query(Assessment).filter(
        Assessment.id.in_(assessment_ids)).all() if assessment_ids else [])}
    for payload in payloads:
        for key, attr in (("creator_name", "creator_id"), ("assignee_name", "assignee_id")):
            user = users.get(payload[attr])
            payload[key] = (user.real_name or user.username) if user else None
        detection = detections.get(payload["detection_id"]) or {}
        payload["detection_cls"] = detection.get("cls")
        payload["detection_cls_name"] = detection.get("cls_name")
        payload["detection_level"] = detection.get("level")
        payload["review_status"] = detection.get("review_status")
        payload["image_id"] = detection.get("image_id")
        payload["task_id"] = detection.get("task_id")
        payload["task_code"] = detection.get("task_code")
        payload["road_id"] = detection.get("road_id")
        payload["road_name"] = detection.get("road_name")
        payload["route_id"] = detection.get("route_id")
        payload["route_name"] = detection.get("route_name")
        payload["video_job_id"] = detection.get("video_job_id")
        payload["timestamp_ms"] = detection.get("timestamp_ms")
        assessment = assessments.get(payload["assessment_id"])
        payload["assessment_level"] = assessment.level if assessment else None
        payload["risk_index"] = (float(assessment.risk_index)
                                 if assessment is not None and assessment.risk_index is not None else None)
        payload["suggestion"] = assessment.suggestion if assessment else None
    return payloads


@router.get("")
def list_orders(status: str = "", overdue: bool = False, priority: str = "",
                detection_id: int | None = None, task_id: int | None = None,
                road_id: int | None = None, route_id: int | None = None,
                mine: bool = False, params=Depends(page_params),
                db: Session = Depends(get_db), user=Depends(get_current_user)):
    q = db.query(WorkOrder)
    if status:
        q = q.filter(WorkOrder.status == status)
    if priority:
        q = q.filter(WorkOrder.priority == priority)
    if detection_id:
        q = q.filter(WorkOrder.detection_id == detection_id)
    if task_id or road_id or route_id:
        q = q.join(Detection, Detection.id == WorkOrder.detection_id)
        if task_id:
            q = q.filter(Detection.task_id == task_id)
        if road_id or route_id:
            q = q.join(Task, Task.id == Detection.task_id)
            if road_id:
                q = q.filter(Task.road_id == road_id)
            if route_id:
                q = q.filter(Task.route_id == route_id)
    if mine:
        q = q.filter(WorkOrder.assignee_id == user.id)
    if overdue:
        q = q.filter(WorkOrder.deadline < datetime.now().date(),
                     WorkOrder.status.notin_(["closed", "done"]))
    return page_payload(q.order_by(desc(WorkOrder.id)), params,
                        lambda rows: order_payloads(db, rows), legacy_limit=300)


@router.get("/{pk}")
def get_order(pk: int, db: Session = Depends(get_db), _u=Depends(get_current_user)):
    o = db.get(WorkOrder, pk)
    if not o:
        raise HTTPException(404, "工单不存在")
    data = order_payloads(db, [o])[0]
    events = db.query(OrderEvent).filter(OrderEvent.order_id == pk)\
        .order_by(OrderEvent.id).all()
    data["events"] = [e.to_dict() for e in events]
    if o.detection_id:
        detection = db.get(Detection, o.detection_id)
        data["detection"] = detection_payloads(db, [detection])[0] if detection else None
    if o.assessment_id:
        assessment = db.get(Assessment, o.assessment_id)
        data["assessment"] = assessment.to_dict() if assessment else None
    return data


@router.post("")
def create_order(body: OrderIn, request: Request, db: Session = Depends(get_db),
                 user=Depends(require_perm("order:manage"))):
    o = WorkOrder(code=next_code(db), status="pending", creator_id=user.id,
                  **_order_values(db, body))
    db.add(o)
    db.flush()
    db.add(OrderEvent(order_id=o.id, event="created", actor_id=user.id,
                      actor_name=user.real_name or user.username, note="工单创建",
                      created_at=datetime.now()))
    write_audit(db, user, "order:create", o.code, body.model_dump(), request)
    return order_payloads(db, [o])[0]


@router.post("/{pk}/action")
def order_action(pk: int, body: ActionIn, request: Request, db: Session = Depends(get_db),
                 user=Depends(get_current_user)):
    o = db.get(WorkOrder, pk)
    if not o:
        raise HTTPException(404, "工单不存在")
    allowed = STATUS_FLOW.get(o.status, [])
    if body.action not in allowed:
        raise HTTPException(409, {
            "message": f"工单当前状态 {o.status} 不能执行 {body.action}",
            "current_status": o.status, "allowed_actions": allowed,
        })

    # 权限：审批/派发/关闭属决策；进度回填属执行方
    if body.action in ("approved", "rejected", "dispatched", "closed") \
            and "order:manage" not in _perms_of(user):
        raise HTTPException(403, "仅管养决策人员可执行该操作")
    if body.action in ("processing", "done") and \
            not (_perms_of(user) & {"order:manage", "order:progress"}):
        raise HTTPException(403, "无工单进度操作权限")

    previous = o.status
    updates = {"status": body.action}
    if body.assignee_id:
        au = db.get(User, body.assignee_id)
        if not au or au.status != "active":
            raise HTTPException(400, "接收人不存在或已停用")
        updates["assignee_id"] = body.assignee_id
        updates["assignee_unit"] = o.assignee_unit or au.org
    if body.actual_cost is not None:
        if body.actual_cost < 0:
            raise HTTPException(400, "实际费用不能为负")
        updates["actual_cost"] = body.actual_cost
    if body.action == "done":
        updates["finish_note"] = body.note

    # 条件更新由数据库裁决并发：两个请求读到同一状态时只有一个能落库。
    changed = db.query(WorkOrder).filter(
        WorkOrder.id == pk, WorkOrder.status == o.status
    ).update(updates, synchronize_session=False)
    if changed != 1:
        db.rollback()
        current = db.query(WorkOrder.status).filter(WorkOrder.id == pk).scalar() or o.status
        raise HTTPException(409, {
            "message": f"工单状态已被其他操作更新，当前状态 {current} 不能执行 {body.action}",
            "current_status": current,
            "allowed_actions": STATUS_FLOW.get(current, []),
        })

    db.add(OrderEvent(order_id=o.id, event=body.action, actor_id=user.id,
                      actor_name=user.real_name or user.username, note=body.note,
                      created_at=datetime.now()))
    write_audit(db, user, f"order:{body.action}", o.code,
                {"from": previous, "to": body.action, "note": body.note}, request)
    db.refresh(o)
    return order_payloads(db, [o])[0]


@router.delete("/{pk}")
def delete_order(pk: int, request: Request, db: Session = Depends(get_db),
                 user=Depends(require_perm("order:manage"))):
    o = db.get(WorkOrder, pk)
    if not o:
        raise HTTPException(404, "工单不存在")
    if o.status != "pending":
        raise HTTPException(400, "仅待审批工单可删除")
    db.delete(o)
    write_audit(db, user, "order:delete", o.code, None, request)
    return {"ok": True}


def _perms_of(user) -> set:
    from app.core.constants import ROLE_PERMS
    return ROLE_PERMS.get(user.role, set())
