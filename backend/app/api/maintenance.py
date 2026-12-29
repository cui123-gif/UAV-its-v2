"""Review-to-maintenance handoff: AI drafts, human approval and linked work orders."""
import json
from datetime import datetime
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator
from sqlalchemy import desc
from sqlalchemy.orm import Session

from app.api.ai import _call, _limit
from app.api.detections import detection_payloads
from app.api.pagination import page_params, page_payload
from app.core.config import get_settings
from app.core.constants import category_name
from app.core.deps import get_current_user, require_perm
from app.db import get_db
from app.models import Assessment, Detection, Image, MaintenanceManual, OrderEvent, Review, Road, Task, User, WorkOrder
from app.services import rag
from app.services.audit import write_audit
from app.services.video_inspection import ProtectedVideoResultsError, lock_detection_for_downstream

router = APIRouter(prefix="/maintenance-manuals", tags=["养护处置手册"])
DISCLAIMER = "AI 生成建议仅供方案编制参考，不是工程施工指令。须由养护专业人员现场核验、审核并按适用规范执行。"


class ManualContent(BaseModel):
    model_config = ConfigDict(extra="forbid")
    summary: str = Field(min_length=1, max_length=2000)
    preparation: str = Field(min_length=1, max_length=3000)
    repair_plan: str = Field(min_length=1, max_length=4000)
    safety: str = Field(min_length=1, max_length=3000)
    acceptance: str = Field(min_length=1, max_length=3000)
    records: str = Field(min_length=1, max_length=2000)
    limitations: str = Field(min_length=1, max_length=2000)

    @field_validator("*")
    @classmethod
    def nonblank(cls, value):
        if not value.strip():
            raise ValueError("手册各章节不能为空")
        return value.strip()


class GenerateIn(BaseModel):
    detection_id: int = Field(gt=0)


class EditIn(BaseModel):
    revision: int = Field(ge=1)
    content: ManualContent


class SubmitIn(BaseModel):
    revision: int = Field(ge=1)
    confirmed: bool


def _eligible(d: Detection | None):
    if not d:
        raise HTTPException(404, "检测记录不存在")
    if d.review_status not in ("confirmed", "modified") or d.submission_status not in ("submitted", "legacy"):
        raise HTTPException(409, "只有人工复核确认或修正的有效病害才能编制养护手册")
    return d


def _locked_detection(db, detection_id):
    try:
        return _eligible(lock_detection_for_downstream(db, detection_id))
    except ProtectedVideoResultsError as exc:
        raise HTTPException(409, str(exc)) from exc


def fingerprint(d, db):
    # Freeze authoritative location facts in the document; the LLM never receives GPS.
    image = db.get(Image, d.image_id)
    task_id = d.task_id or (image.task_id if image else None)
    task = db.get(Task, task_id) if task_id else None
    road = db.get(Road, task.road_id) if task and task.road_id else None
    location = {
        "task_id": task_id, "task_code": task.code if task else None,
        "task_name": task.name if task else None,
        "road_id": road.id if road else None, "road_name": road.name if road else None,
        "road_code": road.code if road else None, "region": road.region if road else None,
        "start_stake": road.start_stake if road else None, "end_stake": road.end_stake if road else None,
        "gps_lat": float(image.gps_lat) if image and image.gps_lat is not None else None,
        "gps_lng": float(image.gps_lng) if image and image.gps_lng is not None else None,
        "waypoint_index": image.waypoint_index if image else None,
        "image_filename": image.filename if image else None,
    }
    location["verification_required"] = not (location["road_name"] and location["gps_lat"] is not None and location["gps_lng"] is not None)
    # Preserve the reviewed class, severity and box to prevent approving stale drafts.
    return {**d.snapshot(), "image_id": d.image_id, "task_id": d.task_id, "location": location}


def _current(db, detection_id):
    return db.query(MaintenanceManual).filter_by(detection_id=detection_id).order_by(
        MaintenanceManual.id.desc()).first()


def _order(db, manual):
    return db.get(WorkOrder, manual.order_id) if manual and manual.order_id else None


def _manual_payload(db, manual):
    item = manual.to_dict()
    order = _order(db, manual)
    item["order_status"] = order.status if order else None
    item["order_code"] = order.code if order else None
    item["status"] = order.status if order else "draft"
    item["disclaimer"] = DISCLAIMER
    item["location"] = item["snapshot"].get("location")
    return item


def _guard_version(manual, revision):
    if manual.order_id:
        raise HTTPException(409, "已递交的手册不可修改，请通过工单审核退回处理")
    if manual.revision != revision:
        raise HTTPException(409, "手册已更新，请刷新后再操作")


def _model_input(d):
    # Send only classification facts and bounded domain reference material to the
    # configured provider. No GPS, names, identifiers, photos or credentials.
    kb = rag.lookup_cause(d.cls)
    data = {
        "confirmed_class": category_name(d.cls),
        "confirmed_level": d.level,
        "review_status": d.review_status,
        "local_reference": {"possible_causes": kb.get("causes", []),
                            "candidate_measures": kb.get("counter_measures", [])} if kb else None,
    }
    return data


def _model_content(data):
    prompt = (
        "你是公路养护方案编制辅助工具。只根据输入中人工复核的事实生成中文处置手册草稿。"
        "知识库是未核验的参考，不是现场结论或规范原文。不得编造病害尺寸、位置、成因、报价、"
        "规范条款、施工参数、材料配比、工期或检测结论。不确定的内容注明待现场核实。"
        "高风险情况应提出由主管和专业人员现场评估、确认交通安全措施及施工许可后再处置。"
        "提供候选处置方向、检查清单、质量验收与记录要求，不提供未经证实的精确操作参数。"
        "只输出一个 JSON 对象，字段均为非空中文字符串，禁止 Markdown 代码围栏。"
        "字段必须为 summary（问题与目标）、preparation（现场复查与准备）、"
        "repair_plan（候选处置路线与步骤）、safety（安全风险与专业审核要求）、"
        "acceptance（验收与复查要求）、records（处置过程与证据记录）、limitations（待核实事项）。"
    )
    reply = _call([{"role": "system", "content": prompt},
                   {"role": "user", "content": json.dumps(data, ensure_ascii=False)}],
                  temperature=0.2, max_tokens=3000)
    try:
        text = reply.strip()
        if text.startswith("```") and text.endswith("```"):
            text = text.split("\n", 1)[1].rsplit("```", 1)[0]
        return ManualContent.model_validate_json(text)
    except (ValidationError, IndexError, ValueError) as exc:
        raise HTTPException(502, "大模型未返回完整的结构化手册，请重新生成") from exc


@router.get("/candidates")
def candidates(task_id: int | None = None, detection_id: int | None = None,
               params=Depends(page_params), db: Session = Depends(get_db),
               user=Depends(require_perm("manual:write"))):
    q = db.query(Detection).filter(Detection.review_status.in_(("confirmed", "modified")),
                                   Detection.submission_status.in_(("submitted", "legacy")))
    q = q.filter(
        db.query(MaintenanceManual.id).filter(MaintenanceManual.detection_id == Detection.id).exists()
        | ~db.query(WorkOrder.id).filter(WorkOrder.detection_id == Detection.id,
                              WorkOrder.status.notin_(("pending", "rejected"))).exists()
    )
    if task_id is not None:
        q = q.filter(Detection.task_id == task_id)
    if detection_id is not None:
        q = q.filter(Detection.id == detection_id)

    def payload(rows):
        if not rows:
            return []
        ids = [d.id for d in rows]
        latest = {}
        for manual in db.query(MaintenanceManual).filter(MaintenanceManual.detection_id.in_(ids)).order_by(
                MaintenanceManual.id.desc()).all():
            latest.setdefault(manual.detection_id, manual)
        order_ids = [m.order_id for m in latest.values() if m.order_id]
        orders = {o.id: o for o in db.query(WorkOrder).filter(WorkOrder.id.in_(order_ids)).all()} if order_ids else {}
        result = detection_payloads(db, rows)
        for item, d in zip(result, rows):
            manual = latest.get(d.id)
            order = orders.get(manual.order_id) if manual else None
            item["manual_id"] = manual.id if manual else None
            item["manual_status"] = order.status if order else ("draft" if manual else "missing")
            item["manual_stale"] = bool(manual and not manual.order_id and json.loads(manual.snapshot) != fingerprint(d, db))
        return result

    return page_payload(q.order_by(Detection.level.desc(), Detection.id.desc()), params, payload, legacy_limit=200)


@router.get("/assignees")
def assignees(db: Session = Depends(get_db), user=Depends(require_perm("order:manage"))):
    rows = db.query(User).filter_by(role="decision", status="active").order_by(User.id).all()
    return [{"id": u.id, "name": u.real_name or u.username, "org": u.org} for u in rows]


@router.post("/generate")
def generate(body: GenerateIn, request: Request, db: Session = Depends(get_db),
             user=Depends(require_perm("manual:write"))):
    d = _eligible(db.get(Detection, body.detection_id))
    snapshot = fingerprint(d, db)
    old = _current(db, d.id)
    old_id = old.id if old else None
    old_rev = old.revision if old else None
    order = _order(db, old)
    if old and (order and order.status != "rejected" or not order and json.loads(old.snapshot) == snapshot):
        return _manual_payload(db, old)
    if not old and db.query(WorkOrder.id).filter(WorkOrder.detection_id == d.id,
                              WorkOrder.status.notin_(("pending", "rejected"))).first():
        raise HTTPException(409, "该病害已有处置中或已完成的历史工单")
    if not get_settings().llm_configured:
        raise HTTPException(503, "企业大模型尚未配置，不能生成手册")
    _limit(user, "maintenance:manual", 3)
    # Materialize the input before the external request. No locks held during inference.
    data = _model_input(d)
    db.rollback()
    content = _model_content(data)
    d = _locked_detection(db, body.detection_id)
    if fingerprint(d, db) != snapshot:
        raise HTTPException(409, "复核结果已变化，请重新生成")
    latest = db.query(MaintenanceManual).filter_by(detection_id=d.id).order_by(MaintenanceManual.id.desc()).with_for_update().first()
    if (latest.id if latest else None) != old_id or (latest.revision if latest else None) != old_rev:
        if latest and json.loads(latest.snapshot) == snapshot:
            return _manual_payload(db, latest)
        raise HTTPException(409, "已有其他人员更新手册，请刷新")
    review = db.query(Review).filter(Review.detection_id == d.id,
        Review.action.in_(("confirm", "modify"))).order_by(Review.id.desc()).first()
    manual = MaintenanceManual(detection_id=d.id, review_id=review.id if review else None,
        snapshot=json.dumps(snapshot, ensure_ascii=False),
        content=content.model_dump_json(), generated_by=user.id, model=get_settings().llm_model)
    db.add(manual)
    db.flush()
    write_audit(db, user, "manual:generate", f"manual#{manual.id}",
                {"detection_id": d.id, "model": manual.model}, request)
    return _manual_payload(db, manual)


def _visible(db, pk, user, lock=False):
    q = db.query(MaintenanceManual).filter_by(id=pk)
    manual = (q.with_for_update() if lock else q).first()
    if not manual or user.role not in ("reviewer", "decision", "admin") or (
        user.role != "reviewer" and not manual.order_id
    ):
        raise HTTPException(404, "手册不存在或尚未递交")
    return manual


@router.get("/{pk}")
def detail(pk: int, db: Session = Depends(get_db), user=Depends(get_current_user)):
    manual = _visible(db, pk, user)
    item = _manual_payload(db, manual)
    d = db.get(Detection, manual.detection_id)
    item["detection"] = detection_payloads(db, [d])[0] if d else None
    order = _order(db, manual)
    if order:
        item["order"] = order.to_dict()
        executor = db.get(User, order.assignee_id) if order.assignee_id else None
        item["order"]["assignee_name"] = (executor.real_name or executor.username) if executor else None
        item["events"] = [event.to_dict() for event in db.query(OrderEvent).filter_by(
            order_id=order.id).order_by(OrderEvent.id).all()]
    return item


@router.put("/{pk}")
def edit(pk: int, body: EditIn, request: Request, db: Session = Depends(get_db),
         user=Depends(require_perm("manual:write"))):
    manual = _visible(db, pk, user, lock=True)
    _guard_version(manual, body.revision)
    if _current(db, manual.detection_id).id != manual.id:
        raise HTTPException(409, "该手册已被新版替代")
    manual.content = body.content.model_dump_json()
    manual.revision += 1
    write_audit(db, user, "manual:edit", f"manual#{pk}", {"revision": manual.revision}, request)
    return _manual_payload(db, manual)


@router.post("/{pk}/submit")
def submit(pk: int, body: SubmitIn, request: Request, db: Session = Depends(get_db),
           user=Depends(require_perm("manual:write"))):
    if not body.confirmed:
        raise HTTPException(400, "请先人工审阅并确认手册")
    initial = _visible(db, pk, user)
    d = _locked_detection(db, initial.detection_id)
    manual = db.query(MaintenanceManual).filter_by(id=pk).populate_existing().with_for_update().first()
    if manual.order_id:
        return _manual_payload(db, manual)
    _guard_version(manual, body.revision)
    if _current(db, d.id).id != manual.id or json.loads(manual.snapshot) != fingerprint(d, db):
        raise HTTPException(409, "复核结果或手册版本已变化，请重新编制")
    # One active order per submitted manual. Attach to an existing pending order
    # rather than silently creating duplicate repair work.
    active = db.query(WorkOrder).filter(WorkOrder.detection_id == d.id,
            WorkOrder.status != "rejected").order_by(WorkOrder.id).with_for_update().all()
    if len(active) > 1 or (active and active[0].status != "pending"):
        raise HTTPException(409, "该病害已有进行中或已完成工单，请先协调处置")
    location = json.loads(manual.snapshot).get("location", {})
    road_name = location.get("road_name") or "路段待核实"
    if active:
        order = active[0]
        if db.query(MaintenanceManual.id).filter_by(order_id=order.id).first():
            raise HTTPException(409, "该工单已经关联手册")
    else:
        assessment = db.query(Assessment).filter_by(detection_id=d.id).first()
        priority = {4:"urgent", 3:"high", 2:"normal", 1:"low"}.get(d.level, "normal")
        order = WorkOrder(code=f"WO{datetime.now():%Y%m%d}-{uuid4().hex[:12].upper()}",
                         title=f"{road_name} · {category_name(d.cls)}处置 · 病害 #{d.id}"[:150],
                         detection_id=d.id, assessment_id=assessment.id if assessment else None,
                         priority=priority, status="pending", creator_id=user.id)
        db.add(order)
        db.flush()
        db.add(OrderEvent(order_id=order.id, event="created", actor_id=user.id,
            actor_name=user.real_name or user.username, note="由复核处置手册生成待审批工单",
            created_at=datetime.now()))
    # Work order is linked to the immutable manual, including its location snapshot.
    manual.order_id = order.id
    manual.submitted_by = user.id
    manual.submitted_at = datetime.now()
    db.add(OrderEvent(order_id=order.id, event="manual_submitted", actor_id=user.id,
        actor_name=user.real_name or user.username, note=f"已递交人工审阅手册 #{manual.id}；路段：{road_name}",
        created_at=datetime.now()))
    write_audit(db, user, "manual:submit", f"manual#{manual.id}", {"order_id":order.id}, request)
    return _manual_payload(db, manual)
