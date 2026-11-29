"""Protected delivery of uploaded inspection imagery.

local: 校验 HMAC 签名后 FileResponse 返回本地文件。
obs: 校验 HMAC 签名后 302 重定向到 OBS 预签名 URL（前端也可直接用预签名 URL 不走本端点）。
"""
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse, RedirectResponse
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db import get_db
from app.models import Image
from app.services import obs
from app.services.media_access import valid_image_signature

router = APIRouter()
settings = get_settings()


@router.get("/uploads/{storage_path:path}")
def get_uploaded_image(storage_path: str, expires: str = "", signature: str = "",
                       db: Session = Depends(get_db)):
    if not valid_image_signature(storage_path, expires, signature):
        raise HTTPException(403, "影像链接无效或已过期")
    image = db.query(Image).filter(Image.storage_path == storage_path).first()
    if image is None:
        raise HTTPException(404, "影像不存在")
    if obs.is_enabled():
        return RedirectResponse(obs.presigned_get_url(storage_path, 300))
    root = settings.upload_path.resolve()
    target = (root / storage_path).resolve()
    if not target.is_relative_to(root) or not target.is_file():
        raise HTTPException(404, "影像文件不存在")
    mime = {"JPEG": "image/jpeg", "TIFF": "image/tiff", "PNG": "image/png",
            "MP4": "video/mp4"}.get(image.format, "application/octet-stream")
    return FileResponse(target, media_type=mime, headers={
        "Cache-Control": "private, max-age=60", "Referrer-Policy": "no-referrer",
    })
