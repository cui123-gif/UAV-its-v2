"""AI 检测结果：列表/详情/触发推理（单张与批量）。

触发推理需要 detect:trigger 权限；无 ONNX 权重时 ai-service 返回 503，此处原样上抛。
列表支持按影像、视频巡检任务、路段、航线深链过滤，便于全局数据联动跳转。
"""
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy import desc
from sqlalchemy.orm import Session

from app.api.pagination import page_params, page_payload
from app.core.deps import get_current_user, require_perm
from app.db import get_db
from app.models import (
    Assessment, Detection, FlightRoute, Image, Review, Road, Task, VideoInspectionJob,
    VideoJobFrame, WorkOrder,
)
from app.services import detect_pipeline
from app.services.audit import write_audit
from app.services.params import detect_thresholds
from app.services.video_inspection import keyframe_track_ids

router = APIRouter(prefix="/detections", tags=["检测"])
OptionalConfidence = Annotated[float | None, Query(ge=0, le=1)]


def _batch(db: Session, model, ids: set[int]) -> dict:
    if not ids:
        return {}
    return {row.id: row for row in db.query(model).filter(model.id.in_(ids)).all()}


def detection_payloads(db: Session, rows: list[Detection]) -> list[dict]:
    """批量补全检测的上下游：影像、所属任务/路段/航线、视频帧位置与下游复核/工单。"""
    if not rows:
        return []
    images = _batch(db, Image, {row.image_id for row in rows})
    task_ids = {row.task_id for row in rows if row.task_id}
    tasks = _batch(db, Task, task_ids)
    roads = _batch(db, Road, {task.road_id for task in tasks.values() if task.road_id})
    routes = _batch(db, FlightRoute, {task.route_id for task in tasks.values() if task.route_id})
    image_ids = set(images)
    frames: dict[int, VideoJobFrame] = {}
    if image_ids:
        for frame in db.query(VideoJobFrame).filter(
                VideoJobFrame.image_id.in_(image_ids)).order_by(VideoJobFrame.id).all():
            frames.setdefault(frame.image_id, frame)
    jobs = _batch(db, VideoInspectionJob, {frame.job_id for frame in frames.values()})
    track_ids = {image_id: keyframe_track_ids(images[image_id]) for image_id in frames}
    detection_ids = {row.id for row in rows}
    assessments = {}
    if detection_ids:
        for item in db.query(Assessment).filter(
                Assessment.detection_id.in_(detection_ids)).order_by(Assessment.id).all():
            assessments[item.detection_id] = item
    order_counts: dict[int, int] = {}
    if detection_ids:
        for detection_id, in db.query(WorkOrder.detection_id).filter(
                WorkOrder.detection_id.in_(detection_ids)).all():
            order_counts[int(detection_id)] = order_counts.get(int(detection_id), 0) + 1
    payloads = []
    for row in rows:
        image = images.get(row.image_id)
        payload = row.to_dict(image)
        task = tasks.get(row.task_id)
        route = routes.get(task.route_id) if task else None
        payload["task_code"] = task.code if task else None
        payload["task_name"] = task.name if task else None
        payload["road_id"] = task.road_id if task else None
        payload["road_name"] = roads[task.road_id].name if task and task.road_id in roads else None
        payload["route_id"] = task.route_id if task else None
        payload["route_name"] = route.name if route else None
        frame = frames.get(row.image_id)
        payload["video_job_id"] = frame.job_id if frame else None
        payload["video_filename"] = jobs[frame.job_id].filename if frame and frame.job_id in jobs else None
        payload["frame_index"] = frame.frame_index if frame else None
        payload["timestamp_ms"] = frame.timestamp_ms if frame else None
        payload["track_id"] = track_ids[row.image_id].get(str(row.id)) if frame else None
        assessment = assessments.get(row.id)
        payload["assessment_id"] = assessment.id if assessment else None
        payload["risk_index"] = (float(assessment.risk_index)
                                 if assessment is not None and assessment.risk_index is not None else None)
        payload["order_count"] = order_counts.get(row.id, 0)
        payloads.append(payload)
    return payloads


def _detection_or_404(db: Session, pk: int) -> Detection:
    detection = db.get(Detection, pk)
    if not detection:
        raise HTTPException(404, "检测结果不存在")
    return detection


@router.get("")
def list_detections(task_id: int | None = None, image_id: int | None = None,
                    job_id: int | None = None, road_id: int | None = None,
                    route_id: int | None = None, level: int | None = None,
                    review_status: str = "", cls: str = "",
                    db: Session = Depends(get_db), _u=Depends(get_current_user),
                    min_conf: Annotated[float | None, Query(ge=0, le=1)] = None,
                    max_conf: Annotated[float | None, Query(ge=0, le=1)] = None,
                    sort: Literal["severity", "confidence_asc", "confidence_desc"] = "severity",
                    params=Depends(page_params)):
    if min_conf is not None and max_conf is not None and min_conf > max_conf:
        raise HTTPException(400, "最低置信度不能大于最高置信度")
    q = db.query(Detection)
    if _u.role == "reviewer":
        q = q.filter(Detection.submission_status.in_(("legacy", "submitted")))
    elif _u.role == "decision":
        q = q.filter(Detection.review_status.in_(("confirmed", "modified")))
    if task_id:
        q = q.filter(Detection.task_id == task_id)
    if image_id:
        q = q.filter(Detection.image_id == image_id)
    if job_id:
        if not db.get(VideoInspectionJob, job_id):
            raise HTTPException(404, "视频巡检任务不存在")
        q = q.join(VideoJobFrame, VideoJobFrame.image_id == Detection.image_id).filter(
            VideoJobFrame.job_id == job_id)
    if road_id or route_id:
        q = q.join(Task, Task.id == Detection.task_id)
        if road_id:
            q = q.filter(Task.road_id == road_id)
        if route_id:
            q = q.filter(Task.route_id == route_id)
    if level:
        q = q.filter(Detection.level == level)
    if review_status in ("draft", "returned"):
        q = q.filter(Detection.submission_status == review_status)
    elif review_status:
        q = q.filter(Detection.review_status == review_status,
                     Detection.submission_status.in_(("legacy", "submitted")))
    if cls:
        q = q.filter(Detection.cls == cls)
    if min_conf is not None:
        q = q.filter(Detection.conf >= min_conf)
    if max_conf is not None:
        q = q.filter(Detection.conf <= max_conf)
    if sort == "severity":
        q = q.order_by(Detection.level.desc())
    else:
        confidence_order = Detection.conf.asc() if sort == "confidence_asc" else Detection.conf.desc()
        q = q.order_by(Detection.conf.is_(None), confidence_order)
    return page_payload(q.order_by(desc(Detection.id)), params,
                        lambda rows: detection_payloads(db, rows), legacy_limit=500)


@router.get("/{pk}")
def get_detection(pk: int, db: Session = Depends(get_db), _u=Depends(get_current_user)):
    detection = _detection_or_404(db, pk)
    if _u.role == "reviewer" and detection.submission_status not in ("legacy", "submitted"):
        raise HTTPException(404, "结果尚未提交复核")
    if _u.role == "decision" and detection.review_status not in ("confirmed", "modified"):
        raise HTTPException(404, "结果尚未完成人工复核")
    payload = detection_payloads(db, [detection])[0]
    payload["reviews"] = [item.to_dict() for item in db.query(Review).filter(
        Review.detection_id == pk).order_by(Review.id).all()]
    payload["assessment"] = None
    assessment = db.query(Assessment).filter(
        Assessment.detection_id == pk).order_by(desc(Assessment.id)).first()
    if assessment:
        payload["assessment"] = assessment.to_dict()
    payload["orders"] = [item.to_dict() for item in db.query(WorkOrder).filter(
        WorkOrder.detection_id == pk).order_by(WorkOrder.id).all()]
    return payload


@router.post("/detect/image/{image_id}")
def detect_image(image_id: int, request: Request, conf: OptionalConfidence = None,
                 iou: OptionalConfidence = None,
                 db: Session = Depends(get_db), user=Depends(require_perm("detect:trigger"))):
    img = db.query(Image).filter_by(id=image_id).with_for_update().first()
    if not img:
        raise HTTPException(404, "影像不存在")
    db.query(Detection).filter_by(image_id=image_id).with_for_update().all()
    from app.models import ReviewSubmission, MaintenanceManual
    from app.services.submission_protection import image_in_submission
    if db.query(MaintenanceManual.id).join(Detection, Detection.id == MaintenanceManual.detection_id).filter(
        Detection.image_id == img.id).first():
        raise HTTPException(409, "已有养护手册的证据不可重新检测")
    if image_in_submission(db, img.id):
        raise HTTPException(409, "已提交的证据不可重新检测，请上传补充影像")
    if db.query(Detection.id).filter(Detection.image_id == img.id,
            Detection.submission_status.in_(("submitted", "returned"))).first() or db.query(ReviewSubmission.id).filter_by(scope="image", scope_id=img.id).first():
        raise HTTPException(409, "已提交的证据不可重新检测，请上传补充影像")
    if img.format == "MP4":
        raise HTTPException(400, "视频暂不支持逐帧推理（当前仅处理 JPEG/TIFF）")
    conf, iou = detect_thresholds(db, conf, iou)
    try:
        result = detect_pipeline.detect_one(db, img, conf, iou)
    except HTTPException:
        img.detect_status = "failed"
        db.commit()
        raise
    write_audit(db, user, "detect:image", img.filename,
                {"count": len(result), "conf": conf, "iou": iou}, request)
    return {"image_id": image_id, "detections": result, "conf": conf, "iou": iou}


@router.post("/detect/task/{task_id}")
def detect_task(task_id: int, request: Request, conf: OptionalConfidence = None,
                iou: OptionalConfidence = None,
                db: Session = Depends(get_db), user=Depends(require_perm("detect:trigger"))):
    task = db.get(Task, task_id)
    if not task:
        raise HTTPException(404, "任务不存在")
    conf, iou = detect_thresholds(db, conf, iou)
    stat = detect_pipeline.detect_batch(db, task, conf, iou)
    stat.update({"conf": conf, "iou": iou})
    write_audit(db, user, "detect:batch", task.code, stat, request)
    return stat
