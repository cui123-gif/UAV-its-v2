"""Private, streaming storage for original flight videos."""
import hashlib
import re
import uuid
from dataclasses import dataclass
from pathlib import Path

from fastapi import HTTPException, UploadFile

from app.core.config import get_settings

settings = get_settings()
CHUNK_SIZE = 1024 * 1024
MEDIA_TYPES = {
    ".mp4": ("MP4", {"video/mp4", "application/octet-stream"}),
    ".mov": ("MOV", {"video/quicktime", "application/octet-stream"}),
    ".avi": ("AVI", {"video/x-msvideo", "video/avi", "application/octet-stream"}),
    ".mkv": ("MKV", {"video/x-matroska", "application/octet-stream"}),
    ".jpg": ("JPEG", {"image/jpeg", "application/octet-stream"}),
    ".jpeg": ("JPEG", {"image/jpeg", "application/octet-stream"}),
    ".png": ("PNG", {"image/png", "application/octet-stream"}),
    ".tif": ("TIFF", {"image/tiff", "application/octet-stream"}),
    ".tiff": ("TIFF", {"image/tiff", "application/octet-stream"}),
}


@dataclass(frozen=True)
class StoredVideo:
    filename: str
    storage_path: str
    format: str
    size_bytes: int
    checksum: str


def _safe_segment(value: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9_.-]+", "_", value).strip("._")
    return cleaned[:80] or "unsorted"


def _inside_private(relative_or_absolute: str | Path) -> Path:
    root = settings.video_private_path.resolve()
    candidate = Path(relative_or_absolute)
    resolved = candidate.resolve() if candidate.is_absolute() else (root / candidate).resolve()
    if not resolved.is_relative_to(root):
        raise ValueError("video path escapes private storage")
    return resolved


def _video_format(file: UploadFile) -> tuple[str, str]:
    suffix = Path(file.filename or "").suffix.lower()
    entry = MEDIA_TYPES.get(suffix)
    if not entry:
        raise HTTPException(400, f"不支持的媒体格式 {suffix or '(无后缀)'}")
    fmt, mimes = entry
    content_type = (file.content_type or "application/octet-stream").lower()
    if content_type not in mimes:
        raise HTTPException(400, f"文件类型与扩展名不匹配：{content_type}")
    return fmt, suffix


def save_video_upload(file: UploadFile, task_code: str,
                      max_mb: int | None = None) -> StoredVideo:
    fmt, suffix = _video_format(file)
    root = settings.video_private_path.resolve()
    folder = root / _safe_segment(task_code)
    folder.mkdir(parents=True, exist_ok=True)
    token = uuid.uuid4().hex
    partial = _inside_private(folder / f".{token}.part")
    final = _inside_private(folder / f"{token}{suffix}")
    limit_mb = int(max_mb or settings.video_max_mb)
    max_bytes = limit_mb * 1024 * 1024
    digest = hashlib.sha256()
    total = 0
    try:
        with partial.open("wb") as output:
            while True:
                chunk = file.file.read(CHUNK_SIZE)
                if not chunk:
                    break
                total += len(chunk)
                if total > max_bytes:
                    raise HTTPException(413,
                                        f"文件大小超过 {limit_mb}MB 上限（系统参数 video_max_mb）")
                digest.update(chunk)
                output.write(chunk)
        if total == 0:
            raise HTTPException(400, "文件内容为空")
        partial.replace(final)
    except Exception:
        partial.unlink(missing_ok=True)
        final.unlink(missing_ok=True)
        raise
    return StoredVideo(
        filename=file.filename or final.name,
        storage_path=final.relative_to(root).as_posix(),
        format=fmt,
        size_bytes=total,
        checksum=digest.hexdigest(),
    )


def delete_private_video(storage_path: str) -> None:
    target = _inside_private(storage_path)
    target.unlink(missing_ok=True)
