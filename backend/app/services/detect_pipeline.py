"""批量推理编排：线程池并发调用 ai-service，写回影像检测状态与任务进度。

无权重时 ai-client 抛 503，本层记录失败状态但不伪造结果。
"""
from concurrent.futures import ThreadPoolExecutor, as_completed
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.constants import CATEGORIES, CLS_BASE_LEVEL
from app.models import Detection, Image, ModelVersion, Task
from app.services import ai_client

settings = get_settings()
MAX_WORKERS = 8

CLS_TO_KEY = {v["cls"]: k for k, v in CATEGORIES.items()}


def save_detections(db: Session, image: Image, raw: list[dict], *, commit: bool = True) -> list[Detection]:
    """把 ai-service 返回的原始结果落库（主线程调用，避免多线程共享会话）。"""
    digests = {row["model_sha256"] for row in raw if row.get("model_sha256")}
    versions = dict(db.query(ModelVersion.artifact_sha256, ModelVersion.id)
                    .filter(ModelVersion.artifact_sha256.in_(digests)).all()) if digests else {}
    image.detect_status = "detecting"
    db.flush()

    saved: list[Detection] = []
    for d in raw:
        cls = d.get("cls", "")
        key = CLS_TO_KEY.get(cls)
        cat = CATEGORIES.get(key, {}).get("category") if key else None
        bbox = d.get("bbox") or [0, 0, 0, 0]
        det = Detection(
            image_id=image.id,
            task_id=image.task_id,
            model_version_id=versions.get(d.get("model_sha256")),
            source_model_id=d.get("model_id"),
            source_model_sha256=d.get("model_sha256"),
            category=cat,
            cls=cls,
            conf=d.get("conf"),
            bbox_x=bbox[0], bbox_y=bbox[1], bbox_w=bbox[2], bbox_h=bbox[3],
            area_ratio=(bbox[2] * bbox[3]) if len(bbox) == 4 else None,
            level=CLS_BASE_LEVEL.get(cls, 2),
            review_status="pending",
            suspect=1 if d.get("suspect") else 0,
        )
        db.add(det)
        saved.append(det)
    db.flush()
    image.detect_status = "detected"
    if commit:
        db.commit()
    return saved


def detect_one(db: Session, image: Image, conf: float | None = None, iou: float = 0.45) -> list[dict]:
    """对单张影像推理并落库；返回检测结果 dict 列表。"""
    image.detect_status = "detecting"
    db.commit()
    raw = ai_client.detect_image(str(settings.upload_path / image.storage_path), conf=conf, iou=iou)
    return [d.to_dict() for d in save_detections(db, image, raw)]


def detect_batch(db: Session, task: Task, conf: float | None = None, iou: float = 0.45) -> dict:
    """批量推理一个任务下所有未检测影像。返回统计，不伪造成功数。"""
    images = db.query(Image).filter(
        Image.task_id == task.id, Image.detect_status.in_(["undetected", "failed"])
    ).all()
    images = [img for img in images if img.format in ("JPEG", "TIFF")]
    total = len(images)
    if not images:
        return {"total": 0, "success": 0, "failed": 0, "detections": 0, "errors": []}

    ok, fail, det_cnt, errors = 0, 0, 0, []
    results: dict[int, list[dict]] = {}

    def work(img: Image):
        return img.id, ai_client.detect_image(
            str(settings.upload_path / img.storage_path), conf=conf, iou=iou)

    with ThreadPoolExecutor(max_workers=MAX_WORKERS) as pool:
        futures = {pool.submit(work, img): img for img in images}
        for fu in as_completed(futures):
            try:
                img_id, raw = fu.result()
            except Exception as e:  # 含 503：模型未加载
                fail += 1
                errors.append(str(e)[:120])
                continue
            results[img_id] = raw

    for img in images:
        if img.id in results:
            save_detections(db, img, results[img.id])  # 主线程落库
            ok += 1
            det_cnt += len(results[img.id])
        else:
            img.detect_status = "failed"
    db.commit()

    if not fail:
        task.progress_percent = 100
    db.commit()
    return {"total": total, "success": ok, "failed": fail,
            "detections": det_cnt, "errors": errors[:5]}
