"""Asynchronous video sampling and positive disease-frame persistence."""
import json
import logging
import tempfile
from contextlib import nullcontext
from contextvars import copy_context
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from pathlib import Path
from time import perf_counter
from typing import Callable
from uuid import uuid4

import cv2
from sqlalchemy import func, update
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.constants import category_name
from app.db import SessionLocal
from app.models import (
    Assessment, Detection, FlightRoute, Image, Review, Road, Task, User,
    VideoInspectionJob, VideoJobFrame, WorkOrder,
)
from app.services import ai_client
from app.services.detect_pipeline import save_detections
from app.services.params import detect_thresholds
from app.services.storage import save_generated_image
from app.services.video_annotation import BoxTracker, draw_detections

settings = get_settings()
logger = logging.getLogger(__name__)
VIDEO_EXECUTOR = ThreadPoolExecutor(max_workers=1, thread_name_prefix="video-inspection")
IMAGE_MEDIA_FORMATS = {"JPEG", "PNG", "TIFF"}
# 病害时段合并：相邻阳性帧间隔超过 3 个采样周期（且不少于 6 秒）即断段。
SEGMENT_GAP_FACTOR = 3
MIN_SEGMENT_GAP_MS = 6000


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
    if settings.video_worker_external:
        return None  # The committed queued row is the worker's queue entry.
    return VIDEO_EXECUTOR.submit(copy_context().run, process_video_job, job_id)


def _lock_attempt(db: Session, job_id: int, started_at: datetime) -> bool:
    # A locking read sees the current row even in MySQL REPEATABLE READ.
    with db.no_autoflush:
        return db.query(VideoInspectionJob.id).filter(
            VideoInspectionJob.id == job_id,
            VideoInspectionJob.status == "processing",
            VideoInspectionJob.started_at == started_at,
        ).with_for_update().first() is not None


def _increment_image_count(db: Session, task_id: int) -> None:
    db.execute(update(Task).where(Task.id == task_id).values(
        image_count=func.coalesce(Task.image_count, 0) + 1,
    ).execution_options(synchronize_session=False))


def _video_path(job: VideoInspectionJob) -> Path:
    root = settings.video_private_path.resolve()
    path = (root / job.storage_path).resolve()
    if not path.is_relative_to(root):
        raise ValueError("视频路径超出私有存储目录")
    return path


def annotated_video_path(job: VideoInspectionJob) -> Path:
    """Deterministic private output path; no database migration is needed."""
    original = _video_path(job)
    return original.with_name(f"{original.stem}-annotated.mp4")


def _progress(frame_index: int, total_frames: int, sampled: int) -> int:
    if total_frames > 0:
        return min(99, max(1, int((frame_index + 1) / total_frames * 100)))
    return min(99, max(1, int(sampled / max(1, settings.video_max_sampled_frames) * 100)))


def _has_annotated_video(job: VideoInspectionJob) -> bool:
    if job.status != "completed":
        return False
    try:
        return annotated_video_path(job).is_file()
    except (OSError, ValueError):
        return False


def _timing(job: VideoInspectionJob) -> dict:
    """由真实起止时间与进度推算已用/剩余秒数，未开跑的任务返回 None。"""
    elapsed = None
    if job.started_at:
        end = job.finished_at or datetime.now()
        elapsed = round(max(0.0, (end - job.started_at).total_seconds()), 1)
    progress = int(job.progress_percent or 0)
    eta = None
    if elapsed and job.status in {"processing", "retrying"} and 0 < progress < 100:
        eta = round(elapsed * (100 - progress) / progress, 1)
    return {"elapsed_seconds": elapsed, "eta_seconds": eta}


def job_payloads(db: Session, jobs: list[VideoInspectionJob]) -> list[dict]:
    """列表/详情共用的任务负载：附所属巡检任务、路段、航线与输出视频可用性。"""
    if not jobs:
        return []
    task_ids = {job.task_id for job in jobs}
    tasks = {task.id: task for task in db.query(Task).filter(Task.id.in_(task_ids)).all()}
    road_ids = {task.road_id for task in tasks.values() if task.road_id}
    route_ids = {task.route_id for task in tasks.values() if task.route_id}
    roads = {row.id: row for row in (db.query(Road).filter(Road.id.in_(road_ids)).all()
                                     if road_ids else [])}
    routes = {row.id: row for row in (db.query(FlightRoute).filter(FlightRoute.id.in_(route_ids)).all()
                                      if route_ids else [])}
    uploader_ids = {job.uploader_id for job in jobs if job.uploader_id}
    uploaders = {row.id: row for row in (db.query(User).filter(User.id.in_(uploader_ids)).all()
                                         if uploader_ids else [])}
    payloads = []
    for job in jobs:
        payload = job.to_dict()
        task = tasks.get(job.task_id)
        route = routes.get(task.route_id) if task and task.route_id else None
        payload["task_code"] = task.code if task else None
        payload["task_name"] = task.name if task else None
        payload["road_id"] = task.road_id if task else None
        payload["road_name"] = roads[task.road_id].name if task and task.road_id in roads else None
        payload["route_id"] = task.route_id if task else None
        payload["route_name"] = route.name if route else None
        payload["route_waypoint_count"] = route.waypoint_count if route else None
        uploader = uploaders.get(job.uploader_id)
        payload["uploader_name"] = (
            (uploader.real_name or uploader.username) if uploader else None
        )
        payload["has_annotated_video"] = _has_annotated_video(job)
        payload.update(_timing(job))
        payloads.append(payload)
    return payloads


def job_payload(db: Session, job: VideoInspectionJob) -> dict:
    return job_payloads(db, [job])[0]


def keyframe_track_ids(image: Image | None) -> dict[str, int]:
    """Read job-local tracking IDs without changing the existing image schema."""
    if not image or not image.meta_raw:
        return {}
    try:
        metadata = json.loads(image.meta_raw)
    except ValueError:
        return {}
    track_ids = metadata.get("track_ids") if isinstance(metadata, dict) else None
    if not isinstance(track_ids, dict):
        return {}
    return {key: value for key, value in track_ids.items() if type(value) is int and value > 0}


def build_segments(job: VideoInspectionJob, frames: list[VideoJobFrame],
                   detections_by_image: dict[int, list[Detection]],
                   order_detection_ids: set[int] | None = None) -> list[dict]:
    """把阳性帧按时间合并成病害时段，供带框视频时间轴定位。

    仅使用已入库的帧时间戳与检测结果；间隔超过 3 个采样周期即另起一段。
    """
    order_detection_ids = order_detection_ids or set()
    interval_ms = max(1, int(round(float(job.sample_interval_seconds) * 1000)))
    gap_limit_ms = max(interval_ms * SEGMENT_GAP_FACTOR, MIN_SEGMENT_GAP_MS)
    segments: list[dict] = []
    current: dict | None = None
    for frame in frames:
        detections = detections_by_image.get(frame.image_id) or []
        if not detections:
            continue
        if current is not None and frame.timestamp_ms - current["end_ms"] > gap_limit_ms:
            current = None
        if current is None:
            current = {
                "seq": len(segments) + 1, "start_ms": frame.timestamp_ms,
                "end_ms": frame.timestamp_ms, "start_frame": frame.frame_index,
                "end_frame": frame.frame_index, "frame_count": 0, "detection_count": 0,
                "max_level": None, "_classes": {}, "image_ids": [], "_reviews": set(),
                "_order_detections": 0,
            }
            segments.append(current)
        current["end_ms"] = max(current["end_ms"], frame.timestamp_ms)
        current["end_frame"] = max(current["end_frame"], frame.frame_index)
        current["frame_count"] += 1
        current["detection_count"] += len(detections)
        current["image_ids"].append(frame.image_id)
        for detection in detections:
            name = category_name(detection.cls)
            item = current["_classes"].setdefault(detection.cls, {
                "cls": detection.cls, "cls_name": name, "count": 0, "max_conf": None, "level": None,
            })
            item["count"] += 1
            conf = float(detection.conf) if detection.conf is not None else None
            if conf is not None and (item["max_conf"] is None or conf > item["max_conf"]):
                item["max_conf"] = round(conf, 4)
            if detection.level:
                if item["level"] is None or detection.level > item["level"]:
                    item["level"] = int(detection.level)
                if current["max_level"] is None or detection.level > current["max_level"]:
                    current["max_level"] = int(detection.level)
            status = getattr(detection, "submission_status", None)
            current["_reviews"].add(status if status in ("draft", "returned") else detection.review_status)
            if detection.id in order_detection_ids:
                current["_order_detections"] += 1
    out: list[dict] = []
    for segment in segments:
        reviews = segment.pop("_reviews")
        classes = segment.pop("_classes")
        order_count = segment.pop("_order_detections")
        review_status = "pending" if reviews == {"pending"} else (
            next(iter(reviews)) if len(reviews) == 1 else "mixed")
        segment["review_status"] = review_status
        segment["duration_ms"] = segment["end_ms"] - segment["start_ms"]
        segment["order_count"] = order_count
        segment["classes"] = sorted(classes.values(), key=lambda item: (-item["count"], item["cls"]))
        out.append(segment)
    return out


def _detected_frames(capture, detector, use_batch, conf, iou):
    """Yield ordered frames; production inference uses four-frame HTTP batches."""
    pending = []
    frame_index = -1
    with ai_client.video_client() if use_batch else nullcontext() as client:
        while True:
            ok, frame = capture.read()
            if ok:
                frame_index += 1
                encoded, buffer = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, 90])
                if not encoded:
                    raise RuntimeError(f"第 {frame_index} 帧编码失败")
                jpeg = buffer.tobytes()
                if not use_batch:
                    temp_name = None
                    try:
                        with tempfile.NamedTemporaryFile(
                            suffix=".jpg", dir=settings.video_private_path, delete=False
                        ) as temp:
                            temp.write(jpeg)
                            temp_name = temp.name
                        raw = detector(temp_name, conf=conf, iou=iou)
                    finally:
                        if temp_name:
                            Path(temp_name).unlink(missing_ok=True)
                    yield frame_index, frame, jpeg, raw
                    continue
                pending.append((frame_index, frame, jpeg))
            if pending and (not ok or len(pending) == 4):
                results = ai_client.detect_jpegs(
                    [item[2] for item in pending], conf=conf, iou=iou, client=client)
                for item, raw in zip(pending, results):
                    yield *item, raw
                pending.clear()
            if not ok:
                break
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
    use_batch = detector is None
    db = session_factory()
    capture = None
    writer = None
    partial_video: Path | None = None
    uncommitted_image_path: Path | None = None
    attempt = datetime.now().replace(microsecond=0)
    processing_started = perf_counter()
    claimed = 0
    try:
        queue_clock = db.query(func.now()).scalar()
        queued_at = db.query(VideoInspectionJob.updated_at).filter(
            VideoInspectionJob.id == job_id,
            VideoInspectionJob.status == "queued",
        ).scalar()
        claimed = db.query(VideoInspectionJob).filter(
            VideoInspectionJob.id == job_id,
            VideoInspectionJob.status == "queued",
        ).update({
            VideoInspectionJob.status: "processing",
            VideoInspectionJob.started_at: attempt,
            VideoInspectionJob.updated_at: queue_clock,
            VideoInspectionJob.finished_at: None,
            VideoInspectionJob.error_message: None,
        }, synchronize_session=False)
        db.commit()
        if claimed != 1:
            return
        job = db.get(VideoInspectionJob, job_id)
        if not job:
            return
        logger.info("video_started", extra={"job_id": job_id, "queue_seconds": max(
            0, (queue_clock - (queued_at or queue_clock)).total_seconds(),
        )})
        task = db.get(Task, job.task_id)
        if not task:
            raise RuntimeError("关联巡检任务不存在")
        conf, iou = detect_thresholds(db)
        if job.video_format in IMAGE_MEDIA_FORMATS:
            source_path = _video_path(job)
            frame = cv2.imread(str(source_path))
            if frame is None:
                raise RuntimeError("图片无法读取或文件已损坏")
            raw = (detector or ai_client.detect_image)(
                str(source_path), conf=conf, iou=iou,
            )
            if not _lock_attempt(db, job_id, attempt):
                return
            job.total_frames = 1
            job.sampled_frames = 1
            job.progress_percent = 100
            result_ids: list[int] = []
            if raw:
                encoded, buffer = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, 90])
                if not encoded:
                    raise RuntimeError("图片结果编码失败")
                height, width = frame.shape[:2]
                image = save_generated_image(
                    db, buffer.tobytes(), task.id, task.code, job.uploader_id,
                    f"{Path(job.filename).stem}-image.jpg", width, height,
                    {"video_job_id": job.id, "media_type": "image",
                     "frame_index": 0, "timestamp_ms": 0},
                )
                uncommitted_image_path = (settings.upload_path / image.storage_path).resolve()
                saved = save_detections(db, image, raw, commit=False)
                db.add(VideoJobFrame(
                    job_id=job.id, image_id=image.id, frame_index=0, timestamp_ms=0,
                ))
                _increment_image_count(db, task.id)
                job.positive_frames += 1
                job.detection_count += len(saved)
                result_ids.append(image.id)
            job.status = "completed"
            job.finished_at = datetime.now()
            job.result_image_ids = json.dumps(result_ids)
            db.commit()
            uncommitted_image_path = None
            logger.info("video_completed", extra={"job_id": job_id, "duration_seconds": perf_counter() - processing_started})
            return
        capture = cv2.VideoCapture(str(_video_path(job)))
        if not capture.isOpened():
            raise RuntimeError("视频无法读取或文件已损坏")
        fps = float(capture.get(cv2.CAP_PROP_FPS) or 0) or 25.0
        total_frames = max(0, int(capture.get(cv2.CAP_PROP_FRAME_COUNT) or 0))
        job.total_frames = total_frames or None
        interval_frames = max(1, round(fps * float(job.sample_interval_seconds)))
        result_ids: list[int] = []
        tracker = BoxTracker()
        output_video = annotated_video_path(job)
        partial_video = output_video.with_name(f"{output_video.stem}.{uuid4().hex}.partial.mp4")
        last_saved: list[dict] = []

        for frame_index, frame, jpeg, raw in _detected_frames(capture, detector, use_batch, conf, iou):
            if writer is None:
                height, width = frame.shape[:2]
                writer = cv2.VideoWriter(str(partial_video), cv2.VideoWriter_fourcc(*"mp4v"), fps, (width, height))
                if not writer.isOpened():
                    raise RuntimeError("检测结果视频编码器不可用")
            tracked = tracker.update(raw)
            writer.write(draw_detections(frame, tracked))
            job.progress_percent = _progress(frame_index, total_frames, job.sampled_frames)
            is_sample = frame_index % interval_frames == 0 and job.sampled_frames < settings.video_max_sampled_frames
            if not is_sample:
                if frame_index % 25 == 0:
                    if not _lock_attempt(db, job_id, attempt):
                        return
                    job.updated_at = func.now()
                    db.commit()
                continue
            if not _lock_attempt(db, job_id, attempt):
                return
            job.sampled_frames += 1
            job.updated_at = func.now()
            db.commit()
            if not raw:
                continue
            if _is_repeat_frame(raw, last_saved):
                continue
            if not _lock_attempt(db, job_id, attempt):
                return

            height, width = frame.shape[:2]
            image = save_generated_image(
                db, jpeg, task.id, task.code, job.uploader_id,
                f"{Path(job.filename).stem}-frame-{frame_index:06d}.jpg", width, height,
                {"video_job_id": job.id, "frame_index": frame_index,
                 "timestamp_ms": int(frame_index / fps * 1000)},
            )
            uncommitted_image_path = (settings.upload_path / image.storage_path).resolve()
            saved = save_detections(db, image, tracked, commit=False)
            metadata = json.loads(image.meta_raw)
            metadata["track_ids"] = {str(row.id): item["track_id"]
                                     for row, item in zip(saved, tracked, strict=True)}
            image.meta_raw = json.dumps(metadata, ensure_ascii=False)
            db.add(VideoJobFrame(
                job_id=job.id, image_id=image.id, frame_index=frame_index,
                timestamp_ms=int(frame_index / fps * 1000),
            ))
            _increment_image_count(db, task.id)
            job.positive_frames += 1
            job.detection_count += len(saved)
            result_ids.append(image.id)
            job.result_image_ids = json.dumps(result_ids)
            db.commit()
            last_saved = raw
            uncommitted_image_path = None

        if writer is None:
            raise RuntimeError("视频没有可读取的画面")
        writer.release()
        writer = None
        if not _lock_attempt(db, job_id, attempt):
            return
        partial_video.replace(output_video)
        partial_video = None
        job.status = "completed"
        job.progress_percent = 100
        job.finished_at = datetime.now()
        job.result_image_ids = json.dumps(result_ids)
        db.commit()
        logger.info("video_completed", extra={"job_id": job_id, "duration_seconds": perf_counter() - processing_started})
    except Exception as exc:
        db.rollback()
        if writer is not None:
            writer.release()
            writer = None
        if uncommitted_image_path is not None:
            root = settings.upload_path.resolve()
            if uncommitted_image_path.is_relative_to(root):
                uncommitted_image_path.unlink(missing_ok=True)
        if claimed == 1 and _lock_attempt(db, job_id, attempt):
            job = db.get(VideoInspectionJob, job_id)
            job.status = "failed"
            job.error_message = str(exc)[:500]
            job.finished_at = datetime.now()
            db.commit()
            logger.warning("video_failed", extra={"job_id": job_id, "duration_seconds": perf_counter() - processing_started,
                                                  "error_type": type(exc).__name__})
    finally:
        if writer is not None:
            writer.release()
        if capture is not None:
            capture.release()
        try:
            if partial_video is not None:
                partial_video.unlink(missing_ok=True)
        finally:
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
    from app.models import MaintenanceManual
    if detection_ids and (
        db.query(MaintenanceManual.id).filter(MaintenanceManual.detection_id.in_(detection_ids)).first()
        or any(row.submission_status in ("submitted", "returned") for row in detections)
        or db.query(Review.id).filter(Review.detection_id.in_(detection_ids)).first()
        or db.query(Assessment.id).filter(Assessment.detection_id.in_(detection_ids)).first()
        or db.query(WorkOrder.id).filter(WorkOrder.detection_id.in_(detection_ids)).first()
    ):
        raise ProtectedVideoResultsError("已有结果进入复核、评估或工单流程，禁止重试覆盖")
    task = db.query(Task).filter_by(id=job.task_id).populate_existing().with_for_update().first()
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
    annotated_video_path(job).unlink(missing_ok=True)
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


def expire_stalled_video_jobs(db: Session, timeout_seconds: int) -> int:
    """Return stalled jobs to the existing, protected retry flow."""
    now = db.query(func.now()).scalar()
    expired = db.query(VideoInspectionJob).filter(
        VideoInspectionJob.status.in_(("processing", "retrying")),
        VideoInspectionJob.updated_at < now - timedelta(seconds=timeout_seconds),
    ).update({
        VideoInspectionJob.status: "failed",
        VideoInspectionJob.error_message: "视频任务处理超时，请通过任务详情重试",
        VideoInspectionJob.finished_at: datetime.now(),
        VideoInspectionJob.updated_at: now,
    }, synchronize_session=False)
    db.commit()
    return expired
