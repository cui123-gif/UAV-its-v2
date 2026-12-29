"""危害评估（D 类）：规则引擎定级 + 知识库成因/对策/造价，决策人员可人工修正。"""
import json
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.api.pagination import page_params, page_payload
from app.core.deps import get_current_user, require_perm
from app.db import get_db
from app.models import Assessment, Detection, Image
from app.services import assessment as assess_service
from app.services.audit import write_audit
from app.services.video_inspection import ProtectedVideoResultsError, lock_detection_for_downstream

router = APIRouter(prefix="/assessments", tags=["评估"])


class ManualIn(BaseModel):
    level: int
    dimensions: dict | None = None
    suggestion: str | None = None
    est_cost: float | None = None


@router.get("")
def list_assessments(level: int | None = None, params=Depends(page_params),
                     db: Session = Depends(get_db), _u=Depends(get_current_user)):
    q = db.query(Assessment)
    if level:
        q = q.filter(Assessment.level == level)
    return page_payload(q.order_by(Assessment.level.desc(), Assessment.id.desc()), params,
                        lambda rows: [a.to_dict() for a in rows], legacy_limit=300)


@router.get("/{pk}")
def get_assessment(pk: int, db: Session = Depends(get_db), _u=Depends(get_current_user)):
    a = db.get(Assessment, pk)
    if not a:
        raise HTTPException(404, "评估记录不存在")
    data = a.to_dict()
    d = db.get(Detection, a.detection_id)
    if d:
        data["detection"] = d.to_dict(db.get(Image, d.image_id))
    return data


def lock_assessable_detection(db: Session, detection_id: int, role: str) -> Detection:
    """普通评估和草稿共用复核状态及视频重试保护。"""
    try:
        d = lock_detection_for_downstream(db, detection_id)
    except ProtectedVideoResultsError as exc:
        raise HTTPException(409, str(exc)) from exc
    if not d:
        raise HTTPException(404, "检测结果不存在")
    if d.submission_status != "legacy" and (role != "decision" or d.submission_status != "submitted"
                                             or d.review_status not in ("confirmed", "modified")):
        raise HTTPException(409, "新检测须由复核人员确认后交决策人员评估")
    if d.review_status in ("false_positive", "rejected"):
        raise HTTPException(409, "已驳回或误报的检测不能评估")
    return d


@router.post("/generate/{detection_id}")
def generate(detection_id: int, request: Request, db: Session = Depends(get_db),
             user=Depends(get_current_user)):
    if user.role not in ("decision", "operator", "admin"):
        raise HTTPException(403, "无评估生成权限")
    d = lock_assessable_detection(db, detection_id, user.role)
    a = db.query(Assessment).filter_by(detection_id=detection_id).with_for_update().first()
    if a and a.source == "manual":
        raise HTTPException(409, "已人工审定，请在评估列表中调整")
    if not a:
        a = Assessment(detection_id=detection_id)
        db.add(a)
    assess_service.apply_automatic_assessment(a, d)
    write_audit(db, user, "assessment:generate", f"detection#{detection_id}",
                {"level": a.level}, request)
    return a.to_dict()


@router.put("/{pk}")
def manual_adjust(pk: int, body: ManualIn, request: Request, db: Session = Depends(get_db),
                  user=Depends(require_perm("assessment:write"))):
    """决策人员人工修正评估结论（留痕）。"""
    a = db.get(Assessment, pk)
    if not a:
        raise HTTPException(404, "评估记录不存在")
    try:
        det = lock_detection_for_downstream(db, a.detection_id)
    except ProtectedVideoResultsError as exc:
        raise HTTPException(409, str(exc)) from exc
    if not det or det.review_status in ("rejected", "false_positive") or (
        det.submission_status != "legacy" and (det.submission_status != "submitted"
                                               or det.review_status not in ("confirmed", "modified"))
    ):
        raise HTTPException(409, "关联检测已失效，不能调整评估")
    a = db.query(Assessment).filter_by(id=pk).populate_existing().with_for_update().first()
    if not a:
        raise HTTPException(404, "评估记录不存在")
    before = a.to_dict()
    a.level = body.level
    if body.dimensions:
        a.dimensions = json.dumps(body.dimensions, ensure_ascii=False)
    if body.suggestion:
        a.suggestion = body.suggestion
    if body.est_cost is not None:
        a.est_cost = body.est_cost
    a.source = "manual"
    a.assessor_id = user.id
    det.level = body.level
    write_audit(db, user, "assessment:manual", f"assessment#{pk}",
                {"before_level": before["level"], "after_level": body.level}, request)
    return a.to_dict()
