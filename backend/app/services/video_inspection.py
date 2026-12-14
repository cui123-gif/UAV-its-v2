"""Asynchronous video sampling and positive disease-frame persistence."""
import json
import tempfile
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path
from typing import Callable

import cv2
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db import SessionLocal
from app.models import (
    Assessment, Detection, Image, Review, Task, VideoInspectionJob,
    VideoJobFrame, WorkOrder,
)
from app.services import ai_client
from app.services.detect_pipeline import save_detections
from app.services.storage import save_generated_image

settings = get_settings()
VIDEO_EXECUTOR = ThreadPoolExecutor(max_workers=1, thread_name_prefix="video-inspection")


class ProtectedVideoResultsError(RuntimeError):
    """Raised when retry would destroy manually reviewed or downstream data."""


def lock_detection_for_downstream(db: Session, detection_id: int) -> Detection | None:
    """Lock a detection before creating review/assessment/order data.

    The retry path takes the same row lock. If retry claimed the job first, new
    downstream writes are rejected; if downstream locked first, cleanup waits
    and then observes the newly committed protection record.
    """
    detection = db.query(Detection).filter(Detection.id == detection_id).with_for_update().first()
    if not detection:
        return None
    retrying = db.query(VideoInspectionJob.id).join(
        VideoJobFrame, VideoJobFrame.job_id == VideoInspectionJob.id
    ).filter(
        VideoJobFrame.image_id == detection.image_id,
        VideoInspectionJob.status == "retrying",
    ).first()
    if retrying:
        raise ProtectedVideoResultsError("所属视频任务正在重试，暂不能写入复核或处置数据")
    return detection


def submit_video_job(job_id: int):
    return VIDEO_EXECUTOR.submit(process_video_job, job_id)


def _video_path(job: VideoInspectionJob) -> Path:
    root = settings.video_private_path.resolve()
    path = (root / job.storage_path).resolve()
    if not path.is_relative_to(root):
        raise ValueError("视频路径超出私有存储目录")
    return path


def _progress(frame_index: int, total_frames: int, sampled: int) -> int:
    if total_frames > 0:
        return min(99, max(1, int((frame_index + 1) / total_frames * 100)))
    return min(99, max(1, int(sampled / max(1, settings.video_max_sampled_frames) * 100)))


def _iou(a: list[float], b: list[float]) -> float:
    ax1, ay1, aw, ah = a
    bx1, by1, bw, bh = b
    ix = max(0.0, min(ax1 + aw, bx1 + bw) - max(ax1, bx1))
    iy = max(0.0, min(ay1 + ah, by1 + bh) - max(ay1, by1))
    inter = ix * iy
    union = aw * ah + bw * bh - inter
    return inter / union if union > 0 else 0.0


def _is_repeat_frame(raw: list[dict], previous: list[dict]) -> bool:
    """当前帧病害与上一张已保存帧高度重合时判定为重复，避免同一病害刷屏。"""
    if not previous or not raw:
        return False
    matched = 0
    for det in raw:
        box = det.get("bbox") or []
        if len(box) != 4:
            continue
        for old in previous:
            old_box = old.get("bbox") or []
            if old.get("cls") == det.get("cls") and len(old_box) == 4 \
                    and _iou(box, old_box) >= settings.video_dedup_iou:
                matched += 1
                break
    return matched / len(raw) >= settings.video_dedup_ratio


def process_video_job(
    job_id: int,
    session_factory=SessionLocal,
    detector: Callable | None = None,
) -> None:
    """Process one persisted job. Errors are recorded on the job, never fabricated."""
    detector = detector or ai_client.detect_image
    db = session_factory()
    capture = None
    uncommitted_image_path: Path | None = None
    try:
        claimed = db.query(VideoInspectionJob).filter(
            VideoInspectionJob.id == job_id,
            VideoInspectionJob.status == "queued",
        ).update({
            VideoInspectionJob.status: "processing",
            VideoInspectionJob.started_at: datetime.now(),
            VideoInspectionJob.finished_at: None,
            VideoInspectionJob.error_message: None,
        }, synchronize_session=False)
        db.commit()
        if claimed != 1:
            return
        job = db.get(VideoInspectionJob, job_id)
        if not job:
            return
        task = db.get(Task, job.task_id)
        if not task:
            raise RuntimeError("关联巡检任务不存在")
        capture = cv2.VideoCapture(str(_video_path(job)))
        if not capture.isOpened():
            raise RuntimeError("视频无法读取或文件已损坏")
        fps = float(capture.get(cv2.CAP_PROP_FPS) or 0) or 25.0
        total_frames = max(0, int(capture.get(cv2.CAP_PROP_FRAME_COUNT) or 0))
        job.total_frames = total_frames or None
        interval_frames = max(1, round(fps * float(job.sample_interval_seconds)))
        frame_index = -1
        result_ids: list[int] = []
        last_saved: list[dict] = []

        while job.sampled_frames < settings.video_max_sampled_frames:
            ok, frame = capture.read()
            if not ok:
                break
            frame_index += 1
            if frame_index % interval_frames:
                continue
            encoded, buffer = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, 90])
            if not encoded:
                raise RuntimeError(f"第 {frame_index} 帧编码失败")
            job.sampled_frames += 1
            job.progress_percent = _progress(frame_index, total_frames, job.sampled_frames)
            db.commit()

            temp_name = None
            try:
                with tempfile.NamedTemporaryFile(
                    suffix=".jpg", dir=settings.video_private_path, delete=False
                ) as temp:
                    temp.write(buffer.tobytes())
                    temp_name = temp.name
                raw = detector(temp_name, conf=settings.ai_conf_threshold,
                               iou=settings.ai_iou_threshold)
            finally:
                if temp_name:
                    Path(temp_name).unlink(missing_ok=True)
            if not raw:
                continue
            if _is_repeat_frame(raw, last_saved):
                continue

            height, width = frame.shape[:2]
            image = save_generated_image(
                db, buffer.tobytes(), task.id, task.code, job.uploader_id,
                f"{Path(job.filename).stem}-frame-{frame_index:06d}.jpg", width, height,
                {"video_job_id": job.id, "frame_index": frame_index,
                 "timestamp_ms": int(frame_index / fps * 1000)},
            )
            uncommitted_image_path = (settings.upload_path / image.storage_path).resolve()
            saved = save_detections(db, image, raw, commit=False)
            db.add(VideoJobFrame(
                job_id=job.id, image_id=image.id, frame_index=frame_index,
                timestamp_ms=int(frame_index / fps * 1000),
            ))
            task.image_count = (task.image_count or 0) + 1
            job.positive_frames += 1
            job.detection_count += len(saved)
            result_ids.append(image.id)
            job.result_image_ids = json.dumps(result_ids)
            db.commit()
            last_saved = raw
            uncommitted_image_path = None

        job.status = "completed"
        job.progress_percent = 100
        job.finished_at = datetime.now()
        job.result_image_ids = json.dumps(result_ids)
        db.commit()
    except Exception as exc:
        db.rollback()
        if uncommitted_image_path is not None:
            root = settings.upload_path.resolve()
            if uncommitted_image_path.is_relative_to(root):
                uncommitted_image_path.unlink(missing_ok=True)
        job = db.get(VideoInspectionJob, job_id)
        if job:
            job.status = "failed"
            job.error_message = str(exc)[:500]
            job.finished_at = datetime.now()
            db.commit()
    finally:
        if capture is not None:
            capture.release()
        db.close()


def cleanup_job_results(db: Session, job: VideoInspectionJob) -> None:
    """Delete every positive frame associated with a job; safe to call repeatedly."""
    rows = db.query(VideoJobFrame).filter(
        VideoJobFrame.job_id == job.id
    ).order_by(VideoJobFrame.id).with_for_update().all()
    image_ids = [row.image_id for row in rows]
    detections = db.query(Detection).filter(
        Detection.image_id.in_(image_ids)
    ).order_by(Detection.id).with_for_update().all() if image_ids else []
    detection_ids = [row.id for row in detections]
    if detection_ids and (
        db.query(Review.id).filter(Review.detection_id.in_(detection_ids)).first()
        or db.query(Assessment.id).filter(Assessment.detection_id.in_(detection_ids)).first()
        or db.query(WorkOrder.id).filter(WorkOrder.detection_id.in_(detection_ids)).first()
    ):
        raise ProtectedVideoResultsError("已有结果进入复核、评估或工单流程，禁止重试覆盖")
    task = db.get(Task, job.task_id)
    removed = 0
    root = settings.upload_path.resolve()
    for row in rows:
        image = db.get(Image, row.image_id)
        if image:
            db.query(Detection).filter(Detection.image_id == image.id).delete(synchronize_session=False)
            path = (root / image.storage_path).resolve()
            if path.is_relative_to(root):
                path.unlink(missing_ok=True)
            db.delete(image)
            removed += 1
        db.delete(row)
    if task:
        task.image_count = max(0, (task.image_count or 0) - removed)
    job.progress_percent = 0
    job.sampled_frames = 0
    job.positive_frames = 0
    job.detection_count = 0
    job.result_image_ids = "[]"
    job.error_message = None
    job.started_at = None
    job.finished_at = None


def recover_interrupted_jobs(db: Session) -> int:
    interrupted = db.query(VideoInspectionJob).filter(
        VideoInspectionJob.status.in_(["processing", "retrying"])
    ).all()
    queued_ids = [row[0] for row in db.query(VideoInspectionJob.id).filter(
        VideoInspectionJob.status == "queued"
    ).order_by(VideoInspectionJob.id).all()]
    for job in interrupted:
        job.status = "failed"
        job.error_message = "服务重启导致任务中断，请重试"
        job.finished_at = datetime.now()
    if interrupted:
        db.commit()
    for job_id in queued_ids:
        submit_video_job(job_id)
    return len(interrupted) + len(queued_ids)
