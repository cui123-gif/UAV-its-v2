"""Persistent asynchronous inspection of real UAV flight videos."""
from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Request, UploadFile, status
from sqlalchemy import desc
from sqlalchemy.orm import Session

from app.core.deps import get_current_user, require_perm
from app.db import get_db
from app.models import Detection, Image, Task, VideoInspectionJob, VideoJobFrame
from app.services import video_storage
from app.services.audit import write_audit
from app.services.video_inspection import (
    ProtectedVideoResultsError, cleanup_job_results, submit_video_job,
)

router = APIRouter(prefix="/video-inspections", tags=["视频巡检"])


def _detail(db: Session, job: VideoInspectionJob) -> dict:
    payload = job.to_dict()
    frame_rows = db.query(VideoJobFrame).filter(
        VideoJobFrame.job_id == job.id
    ).order_by(VideoJobFrame.frame_index).all()
    image_ids = [row.image_id for row in frame_rows]
    images = {image.id: image for image in (
        db.query(Image).filter(Image.id.in_(image_ids)).all() if image_ids else []
    )}
    detections: dict[int, list] = {image_id: [] for image_id in image_ids}
    if image_ids:
        for detection in db.query(Detection).filter(Detection.image_id.in_(image_ids)).all():
            detections.setdefault(detection.image_id, []).append(detection)
    payload["results"] = [{
        "frame_index": row.frame_index,
        "timestamp_ms": row.timestamp_ms,
        "image": images[row.image_id].to_dict(),
        "detections": [item.to_dict(images[row.image_id]) for item in detections.get(row.image_id, [])],
    } for row in frame_rows if row.image_id in images]
    return payload


@router.post("", status_code=status.HTTP_202_ACCEPTED)
def upload_video(
    request: Request,
    file: UploadFile = File(...),
    task_id: int = Form(...),
    sample_interval_seconds: float = Form(2.0, ge=0.5, le=30.0),
    db: Session = Depends(get_db),
    user=Depends(require_perm("video:write")),
):
    task = db.get(Task, task_id)
    if not task:
        raise HTTPException(404, "关联巡检任务不存在")
    stored = video_storage.save_video_upload(file, task.code)
    existing = db.query(VideoInspectionJob).filter(
        VideoInspectionJob.task_id == task_id,
        VideoInspectionJob.checksum == stored.checksum,
    ).first()
    if existing:
        video_storage.delete_private_video(stored.storage_path)
        raise HTTPException(409, {
            "message": "该任务已上传相同视频", "existing_job_id": existing.id,
        })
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
    return job.to_dict()


@router.get("")
def list_jobs(task_id: int | None = None, job_status: str = Query("", alias="status"),
              db: Session = Depends(get_db), _user=Depends(get_current_user)):
    query = db.query(VideoInspectionJob)
    if task_id:
        query = query.filter(VideoInspectionJob.task_id == task_id)
    if job_status:
        query = query.filter(VideoInspectionJob.status == job_status)
    return [job.to_dict() for job in query.order_by(desc(VideoInspectionJob.id)).limit(200).all()]


@router.get("/{job_id}")
def get_job(job_id: int, db: Session = Depends(get_db), _user=Depends(get_current_user)):
    job = db.get(VideoInspectionJob, job_id)
    if not job:
        raise HTTPException(404, "视频巡检任务不存在")
    return _detail(db, job)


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
    job = db.get(VideoInspectionJob, job_id)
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
    return job.to_dict()
