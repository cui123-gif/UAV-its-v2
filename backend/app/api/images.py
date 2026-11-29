"""影像接入：multipart 上传落盘（JPEG/TIFF/MP4，大小上限取系统参数 image_max_mb，SHA-256 去重）。"""
from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Request, UploadFile
from sqlalchemy import desc
from sqlalchemy.orm import Session

from app.api.pagination import page_params, page_payload
from app.core.deps import get_current_user, require_perm
from app.db import get_db
from app.models import Image, Task
from app.services.audit import write_audit
from app.services.storage import delete_upload, save_upload

router = APIRouter(prefix="/images", tags=["影像"])


@router.get("")
def list_images(task_id: int | None = None, detect_status: str = "",
                params=Depends(page_params), db: Session = Depends(get_db),
                _u=Depends(get_current_user)):
    q = db.query(Image)
    if task_id:
        q = q.filter(Image.task_id == task_id)
    if detect_status:
        q = q.filter(Image.detect_status == detect_status)
    return page_payload(q.order_by(desc(Image.id)), params,
                        lambda rows: [i.to_dict() for i in rows], legacy_limit=500)


@router.post("")
async def upload(
    request: Request,
    file: UploadFile = File(...),
    task_id: int | None = Form(None),
    gps_lat: float | None = Form(None),
    gps_lng: float | None = Form(None),
    gps_alt: float | None = Form(None),
    shoot_time: str | None = Form(None),
    waypoint_index: int | None = Form(None),
    db: Session = Depends(get_db),
    user=Depends(require_perm("image:write")),
):
    task_code = "unsorted"
    if task_id:
        task = db.get(Task, task_id)
        if not task:
            raise HTTPException(404, "关联任务不存在")
        task_code = task.code
        task.image_count = (task.image_count or 0) + 1

    img = save_upload(db, file, task_id=task_id, task_code=task_code,
                      uploader_id=user.id, gps_lat=gps_lat, gps_lng=gps_lng,
                      gps_alt=gps_alt, shoot_time=shoot_time,
                      waypoint_index=waypoint_index)
    db.commit()
    write_audit(db, user, "image:upload", img.filename,
                {"task_id": task_id, "size": img.size_bytes}, request)
    return img.to_dict()


@router.delete("/{pk}")
def remove(pk: int, request: Request, db: Session = Depends(get_db),
           user=Depends(require_perm("image:write"))):
    img = db.get(Image, pk)
    if not img:
        raise HTTPException(404, "影像不存在")
    if img.task_id:
        task = db.get(Task, img.task_id)
        if task and task.image_count:
            task.image_count -= 1
    delete_upload(db, img)
    write_audit(db, user, "image:delete", img.filename, None, request)
    return {"ok": True}
