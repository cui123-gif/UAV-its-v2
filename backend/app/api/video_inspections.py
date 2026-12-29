"""Persistent asynchronous inspection of real UAV flight videos."""
from collections import Counter

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Request, UploadFile, status
from fastapi.responses import FileResponse
from sqlalchemy import desc, func
from sqlalchemy.orm import Session

from app.api.base import road_payloads, route_payloads
from app.api.pagination import page_params, page_payload
from app.core.constants import category_name
from app.core.deps import get_current_user, require_perm
from app.db import get_db
from app.models import (
    Assessment, Detection, FlightRoute, Image, Road, Task, VideoInspectionJob, VideoJobFrame,
    WorkOrder, ReviewSubmission,
)
from app.services import video_inspection, video_storage
from app.services.audit import write_audit
from app.services.params import number as param_number
from app.services.video_inspection import (
    ProtectedVideoResultsError, annotated_video_path, cleanup_job_results, submit_video_job,
)

router = APIRouter(prefix="/video-inspections", tags=["视频巡检"])


def _visible_jobs(db, role):
    """Submitted or historical videos only for reviewer; confirmed evidence for decision."""
    if role not in ("reviewer", "decision"):
        return None
    statuses = ("legacy", "submitted") if role == "reviewer" else ("legacy", "submitted")
    query = db.query(VideoJobFrame.job_id).join(Detection, Detection.image_id == VideoJobFrame.image_id).filter(
        Detection.submission_status.in_(statuses))
    if role == "decision":
        query = query.filter(Detection.review_status.in_(("confirmed", "modified")))
    ids = {row[0] for row in query.distinct()}
    if role == "reviewer":
        import json
        for refs, in db.query(ReviewSubmission.evidence_refs):
            ids.update(json.loads(refs)["video_ids"])
    return ids


def _assert_evidence_visible(db, job_id, role):
    visible = _visible_jobs(db, role)
    if visible is not None and job_id not in visible:
        raise HTTPException(404, "该视频尚未进入当前岗位的业务流程")



def _detail(db: Session, job: VideoInspectionJob) -> dict:
    payload = video_inspection.job_payload(db, job)
    payload["annotated_video_url"] = (
        f"/api/video-inspections/{job.id}/annotated-video"
        if payload["has_annotated_video"] else None
    )
    frame_rows = db.query(VideoJobFrame).filter(
        VideoJobFrame.job_id == job.id
    ).order_by(VideoJobFrame.timestamp_ms, VideoJobFrame.frame_index).all()
    image_ids = [row.image_id for row in frame_rows]
    images = {image.id: image for image in (
        db.query(Image).filter(Image.id.in_(image_ids)).all() if image_ids else []
    )}
    detections_by_image: dict[int, list[Detection]] = {}
    detections: list[Detection] = []
    if image_ids:
        detections = db.query(Detection).filter(
            Detection.image_id.in_(image_ids)).order_by(Detection.id).all()
        for detection in detections:
            detections_by_image.setdefault(detection.image_id, []).append(detection)
    results = []
    for row in frame_rows:
        image = images.get(row.image_id)
        if image is None:
            continue
        track_ids = video_inspection.keyframe_track_ids(image)
        results.append({
            "frame_index": row.frame_index,
            "timestamp_ms": row.timestamp_ms,
            "image": image.to_dict(),
            "detections": [
                {**item.to_dict(image), "track_id": track_ids.get(str(item.id))}
                for item in detections_by_image.get(row.image_id, [])
            ],
        })
    payload["results"] = results

    detection_ids = [d.id for d in detections]
    order_ids = {int(row[0]) for row in db.query(WorkOrder.detection_id).filter(
        WorkOrder.detection_id.in_(detection_ids)).all()} if detection_ids else set()
    payload["segments"] = video_inspection.build_segments(
        job, frame_rows, detections_by_image, order_ids)
    review_counts = Counter(d.submission_status if d.submission_status in ("draft", "returned") else d.review_status for d in detections)
    payload["review_summary"] = {
        "total": len(detections),
        "pending": review_counts.get("pending", 0),
        "draft": review_counts.get("draft", 0),
        "returned": review_counts.get("returned", 0),
        "confirmed": review_counts.get("confirmed", 0),
        "modified": review_counts.get("modified", 0),
        "rejected": review_counts.get("rejected", 0),
        "false_positive": review_counts.get("false_positive", 0),
        "assessment_count": int(db.query(func.count(Assessment.id)).filter(
            Assessment.detection_id.in_(detection_ids)).scalar() or 0) if detection_ids else 0,
        "order_count": len(order_ids),
    }
    payload["class_summary"] = [
        {"cls": cls, "cls_name": category_name(cls), "count": count}
        for cls, count in Counter(d.cls for d in detections).most_common()
    ]
    payload["order_count"] = len(order_ids)
    task = db.get(Task, job.task_id)
    payload["task"] = task.to_dict() if task else None
    road = db.get(Road, task.road_id) if task and task.road_id else None
    route = db.get(FlightRoute, task.route_id) if task and task.route_id else None
    payload["road"] = road_payloads(db, [road])[0] if road else None
    payload["route"] = route_payloads(db, [route])[0] if route else None
    return payload


@router.post("", status_code=status.HTTP_202_ACCEPTED)
def upload_video(
    request: Request,
    file: UploadFile = File(...),
    task_id: int = Form(...),
    sample_interval_seconds: float = Form(0.5, ge=0.5, le=30.0),
    db: Session = Depends(get_db),
    user=Depends(require_perm("video:write")),
):
    task = db.get(Task, task_id)
    if not task:
        raise HTTPException(404, "关联巡检任务不存在")
    stored = video_storage.save_video_upload(
        file, task.code, max_mb=param_number(db, "video_max_mb"))
    job = VideoInspectionJob(
        task_id=task_id, uploader_id=user.id, filename=stored.filename,
        storage_path=stored.storage_path, video_format=stored.format,
        size_bytes=stored.size_bytes, checksum=stored.checksum,
        status="queued", progress_percent=0,
        sample_interval_seconds=sample_interval_seconds,
        sampled_frames=0, positive_frames=0, detection_count=0,
        result_image_ids="[]",
    )
    db.add(job); db.commit(); db.refresh(job)
    write_audit(db, user, "video:upload", job.filename,
                {"job_id": job.id, "task_id": task_id, "size": job.size_bytes}, request)
    submit_video_job(job.id)
    return video_inspection.job_payload(db, job)


@router.get("")
def list_jobs(task_id: int | None = None, road_id: int | None = None,
              route_id: int | None = None, device_id: int | None = None,
              job_status: str = Query("", alias="status"), params=Depends(page_params),
              db: Session = Depends(get_db), _user=Depends(get_current_user)):
    query = db.query(VideoInspectionJob)
    visible = _visible_jobs(db, getattr(_user, "role", None))
    if visible is not None:
        query = query.filter(VideoInspectionJob.id.in_(visible))
    if task_id:
        query = query.filter(VideoInspectionJob.task_id == task_id)
    if job_status:
        query = query.filter(VideoInspectionJob.status == job_status)
    if road_id or route_id or device_id:
        query = query.join(Task, Task.id == VideoInspectionJob.task_id)
        if road_id:
            query = query.filter(Task.road_id == road_id)
        if route_id:
            query = query.filter(Task.route_id == route_id)
        if device_id:
            query = query.filter(Task.device_id == device_id)
    return page_payload(query.order_by(desc(VideoInspectionJob.id)), params,
                        lambda rows: video_inspection.job_payloads(db, rows),
                        legacy_limit=200)


@router.get("/{job_id}")
def get_job(job_id: int, db: Session = Depends(get_db), _user=Depends(get_current_user)):
    job = db.get(VideoInspectionJob, job_id)
    if not job:
        raise HTTPException(404, "视频巡检任务不存在")
    _assert_evidence_visible(db, job_id, getattr(_user, "role", None))
    return _detail(db, job)


@router.get("/{job_id}/annotated-video")
def get_annotated_video(job_id: int, db: Session = Depends(get_db),
                        _user=Depends(get_current_user)):
    job = db.get(VideoInspectionJob, job_id)
    if not job:
        raise HTTPException(404, "视频巡检任务不存在")
    _assert_evidence_visible(db, job_id, getattr(_user, "role", None))
    if job.status != "completed":
        raise HTTPException(409, "检测结果视频尚未生成")
    path = annotated_video_path(job)
    if not path.is_file():
        raise HTTPException(404, "检测结果视频文件不存在")
    return FileResponse(path, media_type="video/mp4", filename=f"inspection-{job_id}.mp4")


@router.post("/{job_id}/retry", status_code=status.HTTP_202_ACCEPTED)
def retry_job(job_id: int, request: Request, db: Session = Depends(get_db),
              user=Depends(require_perm("video:write"))):
    job = db.get(VideoInspectionJob, job_id)
    if not job:
        raise HTTPException(404, "视频巡检任务不存在")
    if job.status != "failed":
        raise HTTPException(409, "只有失败任务可以重试")
    claimed = db.query(VideoInspectionJob).filter(
        VideoInspectionJob.id == job_id,
        VideoInspectionJob.status == "failed",
    ).update({VideoInspectionJob.status: "retrying"}, synchronize_session=False)
    db.commit()
    if claimed != 1:
        raise HTTPException(409, "该任务已被其他请求重试")
    job = db.query(VideoInspectionJob).filter(
        VideoInspectionJob.id == job_id,
        VideoInspectionJob.status == "retrying",
    ).populate_existing().with_for_update().first()
    if job is None:
        raise HTTPException(409, "视频任务重试已中断，请刷新后重试")
    try:
        cleanup_job_results(db, job)
    except ProtectedVideoResultsError as exc:
        db.rollback()
        db.query(VideoInspectionJob).filter(
            VideoInspectionJob.id == job_id,
            VideoInspectionJob.status == "retrying",
        ).update({VideoInspectionJob.status: "failed"}, synchronize_session=False)
        db.commit()
        raise HTTPException(409, str(exc)) from exc
    job.status = "queued"; job.error_message = None
    db.commit()
    write_audit(db, user, "video:retry", job.filename, {"job_id": job.id}, request)
    submit_video_job(job.id)
    return video_inspection.job_payload(db, job)
