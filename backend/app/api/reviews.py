"""人工复核：确认/修正/驳回/误报，保存修改前后快照，可追溯。"""
import json
from datetime import datetime
from math import isfinite
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import desc
from sqlalchemy.orm import Session

from app.api.detections import detection_payloads
from app.api.pagination import page_params, page_payload
from app.core.constants import CLS_CATEGORIES, LEVELS
from app.core.deps import get_current_user, require_perm
from app.db import get_db
from app.models import Assessment, Detection, Image, Review, ReviewSubmission, Task, VideoInspectionJob, VideoJobFrame, WorkOrder
from app.services.assessment import apply_automatic_assessment
from app.services.audit import write_audit
from app.services.video_inspection import ProtectedVideoResultsError, lock_detection_for_downstream

router = APIRouter(prefix="/reviews", tags=["复核"])
REVIEW_STATUSES = {"confirm": "confirmed", "modify": "modified", "reject": "rejected",
                   "false_positive": "false_positive", "return": "pending"}


class ReviewIn(BaseModel):
    detection_id: int
    action: str  # confirm | modify | reject | false_positive
    cls: str | None = None
    level: int | None = None
    bbox: list[float] | None = None
    comment: str | None = Field(default=None, max_length=500)


def _apply_correction(detection: Detection, body: ReviewIn) -> None:
    if body.cls is not None and body.cls != detection.cls and body.cls not in CLS_CATEGORIES:
        raise HTTPException(400, "修正类别不在病害字典中")
    if body.level is not None and body.level not in LEVELS:
        raise HTTPException(400, "修正等级须为 1 至 4")
    if body.bbox is not None:
        if len(body.bbox) != 4 or not all(isfinite(value) for value in body.bbox):
            raise HTTPException(400, "检测框须包含四个有限数值")
        x, y, w, h = body.bbox
        if x < 0 or y < 0 or w < 0.001 or h < 0.001 or x + w > 1 or y + h > 1:
            raise HTTPException(400, "检测框须位于影像范围内且宽高有效")
        detection.bbox_x, detection.bbox_y, detection.bbox_w, detection.bbox_h = x, y, w, h
        detection.area_ratio = w * h
    if body.cls is not None:
        detection.cls = body.cls
        detection.category = CLS_CATEGORIES.get(body.cls, detection.category)
    if body.level is not None:
        detection.level = body.level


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
    if d.submission_status not in ("legacy", "submitted"):
        raise HTTPException(409, "该检测尚未提交复核")
    if d.review_status != "pending":
        raise HTTPException(409, "该检测已复核，请刷新待办队列")
    if body.action not in REVIEW_STATUSES:
        raise HTTPException(400, "复核动作不合法")
    comment = (body.comment or "").strip() or None
    if body.action == "modify" and not comment:
        raise HTTPException(400, "修正必须填写复核意见")
    if body.action in ("reject", "return") and not comment:
        raise HTTPException(400, "驳回必须填写复核意见")

    before = d.snapshot()
    assessment_id = None
    if body.action == "modify":
        _apply_correction(d, body)
    if body.action == "return":
        if db.query(WorkOrder.id).filter_by(detection_id=d.id).first():
            raise HTTPException(409, "已有工单的历史结果不能退回补充")
        d.submission_status = "returned"
        d.return_reason = comment
    d.review_status = REVIEW_STATUSES[body.action]
    if body.action == "modify":
        assessment = db.query(Assessment).filter_by(detection_id=d.id).with_for_update().first()
        if assessment and assessment.source == "auto":
            apply_automatic_assessment(assessment, d)
            assessment_id = assessment.id
    after = d.snapshot() if body.action != "confirm" else None

    rec = Review(
        detection_id=d.id, reviewer_id=user.id, action=body.action,
        before_value=json.dumps(before, ensure_ascii=False),
        after_value=json.dumps(after, ensure_ascii=False) if after else None,
        comment=comment,
    )
    db.add(rec)
    detail = {"before": before, "after": after}
    if assessment_id is not None:
        detail["updated_automatic_assessment_id"] = assessment_id
    write_audit(db, user, f"review:{body.action}", f"detection#{d.id}", detail, request)
    return rec.to_dict()


@router.get("/queue")
def queue(level: int | None = None, task_id: int | None = None, params=Depends(page_params),
          db: Session = Depends(get_db), user=Depends(require_perm("review:write"))):
    """待复核队列：按危害等级降序，供复核工作台使用。"""
    q = db.query(Detection).filter(Detection.review_status == "pending",
                                   Detection.submission_status.in_(("legacy", "submitted")))
    if level:
        q = q.filter(Detection.level == level)
    if task_id is not None:
        q = q.filter(Detection.task_id == task_id)
    return page_payload(q.order_by(Detection.level.desc(), Detection.id.desc()), params,
                        lambda rows: detection_payloads(db, rows),
                        legacy_limit=200)


class SubmissionIn(BaseModel):
    scope: Literal["task", "video", "image", "selected"]
    scope_id: int | None = None
    detection_ids: list[int] = Field(default_factory=list, max_length=1000)
    note: str | None = Field(default=None, max_length=500)


@router.post("/submissions")
def submit_results(body: SubmissionIn, request: Request, db: Session = Depends(get_db),
                   user=Depends(require_perm("review:submit"))):
    """Publish finished AI results in one transaction; never copy detection records."""
    q = db.query(Detection)
    evidence = {"image_ids": [], "video_ids": []}
    scope_id = body.scope_id
    if body.scope == "selected":
        if not body.detection_ids:
            raise HTTPException(400, "请选择检测结果")
        q = q.filter(Detection.id.in_(body.detection_ids))
        scope_id = 0
    elif body.scope == "video":
        job = db.query(VideoInspectionJob).filter_by(id=scope_id).with_for_update().first()
        if not job:
            raise HTTPException(404, "视频任务不存在")
        if job.status != "completed":
            raise HTTPException(409, "视频检测完成后才能提交")
        evidence["video_ids"] = [job.id]
        q = q.filter(Detection.image_id.in_(db.query(VideoJobFrame.image_id).filter_by(job_id=job.id)))
    elif body.scope == "image":
        image = db.query(Image).filter_by(id=scope_id).with_for_update().first()
        if not image:
            raise HTTPException(404, "影像不存在")
        if image.detect_status != "detected":
            raise HTTPException(409, "影像检测完成后才能提交")
        if db.query(VideoJobFrame.id).filter_by(image_id=image.id).first():
            raise HTTPException(400, "视频帧请通过所属视频提交")
        evidence["image_ids"] = [image.id]
        q = q.filter(Detection.image_id == image.id)
    else:
        task = db.query(Task).filter_by(id=scope_id).with_for_update().first()
        if not task:
            raise HTTPException(404, "巡检任务不存在")
        images = db.query(Image).filter_by(task_id=task.id).order_by(Image.id).with_for_update().all()
        jobs = db.query(VideoInspectionJob).filter_by(task_id=task.id).order_by(VideoInspectionJob.id).with_for_update().all()
        if not images and not jobs:
            raise HTTPException(409, "任务没有巡检证据")
        if any(i.detect_status != "detected" for i in images) or any(j.status != "completed" for j in jobs):
            raise HTTPException(409, "任务仍有未完成或失败的检测，请先处理")
        video_frames = {r[0] for r in db.query(VideoJobFrame.image_id).filter(
            VideoJobFrame.job_id.in_([j.id for j in jobs])).all()} if jobs else set()
        evidence = {"image_ids": [i.id for i in images if i.id not in video_frames],
                    "video_ids": [j.id for j in jobs]}
        q = q.filter(Detection.task_id == task.id)
    rows = q.order_by(Detection.id).with_for_update().all()
    if body.scope == "selected" and len(rows) != len(set(body.detection_ids)):
        raise HTTPException(404, "部分检测结果不存在")
    pending = [d for d in rows if d.submission_status in ("draft", "returned")]
    note = (body.note or "").strip() or None
    for d in pending:
        image = db.get(Image, d.image_id)
        if not image or image.detect_status != "detected":
            raise HTTPException(409, "存在尚未完成的影像检测")
        incomplete = db.query(VideoInspectionJob.id).join(
            VideoJobFrame, VideoJobFrame.job_id == VideoInspectionJob.id
        ).filter(VideoJobFrame.image_id == d.image_id, VideoInspectionJob.status != "completed").first()
        if incomplete:
            raise HTTPException(409, "存在尚未完成的视频检测")
        if d.submission_status == "returned" and not note:
            raise HTTPException(400, "退回后重新提交须说明补充内容")
    if not pending:
        if rows:
            return {"submitted_count": 0, "already_submitted": True}
        if body.scope == "selected":
            raise HTTPException(400, "没有可提交结果")
        existing = db.query(ReviewSubmission).filter_by(scope=body.scope, scope_id=scope_id,
                                                        detection_ids="[]", evidence_refs=json.dumps(evidence)).first()
        if existing:
            return {"submitted_count": 0, "already_submitted": True, "batch": existing.to_dict()}
    if body.scope == "selected":
        evidence["image_ids"] = sorted({d.image_id for d in pending})
        evidence["video_ids"] = sorted({row[0] for row in db.query(VideoJobFrame.job_id).filter(
            VideoJobFrame.image_id.in_(evidence["image_ids"])).distinct()})
    batch = ReviewSubmission(scope=body.scope, scope_id=scope_id, submitted_by=user.id,
                             detection_ids=json.dumps([d.id for d in pending]),
                             evidence_refs=json.dumps(evidence), note=note)
    db.add(batch)
    db.flush()
    now = datetime.now()
    for d in pending:
        d.submission_status = "submitted"
        d.submission_batch_id = batch.id
        d.submitted_by = user.id
        d.submitted_at = now
        d.review_status = "pending"
    write_audit(db, user, "review:submit", f"submission#{batch.id}",
                {"scope": body.scope, "scope_id": scope_id, "count": len(pending), "note": note}, request)
    return {"submitted_count": len(pending), "batch": batch.to_dict()}


@router.get("/submissions")
def submissions(params=Depends(page_params), db: Session = Depends(get_db),
                user=Depends(get_current_user)):
    if user.role not in ("admin", "operator", "reviewer"):
        raise HTTPException(403, "无提交记录访问权限")
    def payload(rows):
        result = []
        for row in rows:
            item = row.to_dict()
            ids = item["detection_ids"]
            detections = db.query(Detection).filter(Detection.id.in_(ids)).all() if ids else []
            refs = item["evidence_refs"]
            item["images"] = [i.to_dict() for i in db.query(Image).filter(Image.id.in_(refs["image_ids"])).all()] if refs["image_ids"] else []
            item["results"] = [{"id": d.id, "review_status": d.review_status,
                                "submission_status": d.submission_status,
                                "return_reason": d.return_reason,
                                "superseded": d.submission_batch_id != row.id} for d in detections]
            result.append(item)
        return result
    return page_payload(db.query(ReviewSubmission).order_by(ReviewSubmission.id.desc()),
                        params, payload, legacy_limit=200)


@router.post("/submissions/{batch_id}/confirm-empty")
def confirm_empty(batch_id: int, request: Request, db: Session = Depends(get_db),
                  user=Depends(require_perm("review:write"))):
    batch = db.query(ReviewSubmission).filter_by(id=batch_id).with_for_update().first()
    if not batch:
        raise HTTPException(404, "提交批次不存在")
    if json.loads(batch.detection_ids):
        raise HTTPException(409, "含病害的批次必须逐条复核")
    if not batch.empty_reviewed_at:
        batch.empty_reviewed_by = user.id
        batch.empty_reviewed_at = datetime.now()
        write_audit(db, user, "review:confirm-empty", f"submission#{batch.id}", None, request)
    return batch.to_dict()
