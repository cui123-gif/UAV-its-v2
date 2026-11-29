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


@router.post("/generate/{detection_id}")
def generate(detection_id: int, request: Request, db: Session = Depends(get_db),
             user=Depends(require_perm("detect:trigger"))):
    """对检测结果生成评估（检测完成后由操作员触发，或复核通过后自动生成）。"""
    try:
        d = lock_detection_for_downstream(db, detection_id)
    except ProtectedVideoResultsError as exc:
        raise HTTPException(409, str(exc)) from exc
    if not d:
        raise HTTPException(404, "检测结果不存在")
    res = assess_service.evaluate(d)
    a = db.query(Assessment).filter(Assessment.detection_id == detection_id).first()
    if not a:
        a = Assessment(detection_id=detection_id)
        db.add(a)
    a.level = res["level"]
    a.dimensions = json.dumps(res["dimensions"], ensure_ascii=False)
    a.risk_index = res["risk_index"]
    a.cause_analysis = res["cause_analysis"]
    a.suggestion = res["suggestion"]
    a.est_cost = res["est_cost"]
    a.source = "auto"
    d.level = res["level"]  # 评估定级回写初判等级
    write_audit(db, user, "assessment:generate", f"detection#{detection_id}",
                {"level": res["level"]}, request)
    return a.to_dict()


@router.put("/{pk}")
def manual_adjust(pk: int, body: ManualIn, request: Request, db: Session = Depends(get_db),
                  user=Depends(require_perm("assessment:write"))):
    """决策人员人工修正评估结论（留痕）。"""
    a = db.get(Assessment, pk)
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
    det = db.get(Detection, a.detection_id)
    if det:
        det.level = body.level
    write_audit(db, user, "assessment:manual", f"assessment#{pk}",
                {"before_level": before["level"], "after_level": body.level}, request)
    return a.to_dict()
