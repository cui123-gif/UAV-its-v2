"""人工复核：确认/修正/驳回/误报，保存修改前后快照，可追溯。"""
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel
from sqlalchemy import desc
from sqlalchemy.orm import Session

from app.api.pagination import page_params, page_payload
from app.core.deps import get_current_user, require_perm
from app.db import get_db
from app.models import Detection, Image, Review
from app.services.audit import write_audit
from app.services.video_inspection import ProtectedVideoResultsError, lock_detection_for_downstream

router = APIRouter(prefix="/reviews", tags=["复核"])


class ReviewIn(BaseModel):
    detection_id: int
    action: str  # confirm | modify | reject | false_positive
    cls: str | None = None
    level: int | None = None
    bbox: list[float] | None = None
    comment: str | None = None


@router.get("")
def list_reviews(detection_id: int | None = None, params=Depends(page_params),
                 db: Session = Depends(get_db),
                 user=Depends(require_perm("review:write"))):
    q = db.query(Review)
    if detection_id:
        q = q.filter(Review.detection_id == detection_id)
    return page_payload(q.order_by(desc(Review.id)), params,
                        lambda rows: [r.to_dict() for r in rows], legacy_limit=300)


@router.post("")
def create_review(body: ReviewIn, request: Request, db: Session = Depends(get_db),
                  user=Depends(require_perm("review:write"))):
    try:
        d = lock_detection_for_downstream(db, body.detection_id)
    except ProtectedVideoResultsError as exc:
        raise HTTPException(409, str(exc)) from exc
    if not d:
        raise HTTPException(404, "检测结果不存在")
    if body.action not in ("confirm", "modify", "reject", "false_positive"):
        raise HTTPException(400, "复核动作不合法")
    if body.action == "modify" and not body.comment:
        raise HTTPException(400, "修正必须填写复核意见")

    before = d.snapshot()
    if body.action == "confirm":
        d.review_status = "confirmed"
        after = None
    elif body.action == "modify":
        if body.cls:
            d.cls = body.cls
        if body.level:
            d.level = body.level
        if body.bbox and len(body.bbox) == 4:
            d.bbox_x, d.bbox_y, d.bbox_w, d.bbox_h = body.bbox
        d.review_status = "modified"
        after = d.snapshot()
    elif body.action == "reject":
        d.review_status = "rejected"
        after = d.snapshot()
    else:
        d.review_status = "false_positive"
        after = d.snapshot()

    import json
    rec = Review(
        detection_id=d.id, reviewer_id=user.id, action=body.action,
        before_value=json.dumps(before, ensure_ascii=False),
        after_value=json.dumps(after, ensure_ascii=False) if after else None,
        comment=body.comment,
    )
    db.add(rec)
    write_audit(db, user, f"review:{body.action}", f"detection#{d.id}",
                {"before": before, "after": after}, request)
    return rec.to_dict()


@router.get("/queue")
def queue(level: int | None = None, params=Depends(page_params),
          db: Session = Depends(get_db), user=Depends(require_perm("review:write"))):
    """待复核队列：按危害等级降序，供复核工作台使用。"""
    q = db.query(Detection).filter(Detection.review_status == "pending")
    if level:
        q = q.filter(Detection.level == level)
    return page_payload(q.order_by(Detection.level.desc(), Detection.id), params,
                        lambda rows: [d.to_dict(db.get(Image, d.image_id)) for d in rows],
                        legacy_limit=200)
