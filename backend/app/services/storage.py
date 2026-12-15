"""影像存储抽象层：local=本地磁盘，obs=华为云 OBS，由 storage_backend 配置切换。

约定：库内只保存相对路径（相对 uploads 目录 / OBS key 去前缀），切换 backend 无需迁移。
"""
import hashlib
import json
import uuid
from datetime import datetime
from pathlib import Path

from fastapi import HTTPException, UploadFile
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.constants import IMAGE_FORMATS
from app.models import Image
from app.services import obs, params

settings = get_settings()

EXT_TO_FORMAT = {ext: fmt for fmt, exts in IMAGE_FORMATS.items() for ext in exts}
_MIME = {"JPEG": "image/jpeg", "TIFF": "image/tiff", "PNG": "image/png", "MP4": "video/mp4"}


def _validate(db: Session, file: UploadFile, data: bytes) -> str:
    suffix = Path(file.filename or "").suffix.lower()
    fmt = EXT_TO_FORMAT.get(suffix)
    if not fmt:
        raise HTTPException(400, f"不支持的文件格式 {suffix}，仅允许 JPEG/TIFF/MP4")
    max_mb = int(params.number(db, "image_max_mb") or settings.image_max_mb)
    if len(data) > max_mb * 1024 * 1024:
        raise HTTPException(413, f"单文件大小超过 {max_mb}MB 上限（系统参数 image_max_mb）")
    if not data:
        raise HTTPException(400, "文件内容为空")
    return fmt


def save_upload(
    db: Session,
    file: UploadFile,
    task_id: int | None = None,
    task_code: str = "unsorted",
    uploader_id: int | None = None,
    gps_lat: float | None = None,
    gps_lng: float | None = None,
    gps_alt: float | None = None,
    shoot_time: str | None = None,
    waypoint_index: int | None = None,
) -> Image:
    data = file.file.read()
    fmt = _validate(db, file, data)

    checksum = hashlib.sha256(data).hexdigest()
    exist = db.query(Image).filter(Image.checksum == checksum).first()
    if exist:
        raise HTTPException(409, f"该文件已存在（重复影像，ID={exist.id}）")

    now = datetime.now()
    rel_dir = f"{now:%Y%m}/{task_code}"
    suffix = Path(file.filename or "").suffix.lower() or f".{fmt.lower()}"
    rel_path = f"{rel_dir}/{uuid.uuid4().hex}{suffix}"
    if obs.is_enabled():
        obs.put_object(rel_path, data, _MIME.get(fmt, "application/octet-stream"))
    else:
        abs_dir = settings.upload_path / rel_dir
        abs_dir.mkdir(parents=True, exist_ok=True)
        (settings.upload_path / rel_path).write_bytes(data)

    img = Image(
        task_id=task_id,
        filename=file.filename or rel_path.split("/")[-1],
        storage_path=rel_path,
        format=fmt,
        size_bytes=len(data),
        gps_lat=gps_lat, gps_lng=gps_lng, gps_alt=gps_alt,
        shoot_time=datetime.fromisoformat(shoot_time) if shoot_time else None,
        waypoint_index=waypoint_index,
        checksum=checksum,
        detect_status="undetected",
        uploader_id=uploader_id,
    )
    db.add(img)
    db.flush()
    return img


def delete_upload(db: Session, image: Image) -> None:
    if obs.is_enabled():
        obs.delete_object(image.storage_path)
    else:
        abs_path = settings.upload_path / image.storage_path
        if abs_path.exists():
            abs_path.unlink()
    db.delete(image)
    db.commit()


def save_generated_image(
    db: Session,
    data: bytes,
    task_id: int,
    task_code: str,
    uploader_id: int | None,
    filename: str,
    width: int,
    height: int,
    meta: dict | None = None,
) -> Image:
    """Persist a server-generated JPEG frame through the existing image model."""
    checksum = hashlib.sha256(data).hexdigest()
    rel_dir = f"{task_code}/video-frames"
    rel_path = f"{rel_dir}/{uuid.uuid4().hex}.jpg"
    if obs.is_enabled():
        obs.put_object(rel_path, data, "image/jpeg")
    else:
        abs_dir = settings.upload_path / rel_dir
        abs_dir.mkdir(parents=True, exist_ok=True)
        (settings.upload_path / rel_path).write_bytes(data)
    image = Image(
        task_id=task_id, filename=filename, storage_path=rel_path, format="JPEG",
        size_bytes=len(data), width=width, height=height, checksum=checksum,
        detect_status="detecting", uploader_id=uploader_id,
        meta_raw=json.dumps(meta or {}, ensure_ascii=False),
    )
    db.add(image)
    db.flush()
    return image
