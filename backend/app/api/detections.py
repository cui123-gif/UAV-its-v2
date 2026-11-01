"""AI 检测结果：列表/详情/触发推理（单张与批量）。

触发推理需要 detect:trigger 权限；无 ONNX 权重时 ai-service 返回 503，此处原样上抛。
"""
from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import desc
from sqlalchemy.orm import Session

from app.core.deps import get_current_user, require_perm
from app.db import get_db
from app.models import Detection, Image, Task
from app.services import detect_pipeline
from app.services.audit import write_audit

router = APIRouter(prefix="/detections", tags=["检测"])


@router.get("")
def list_detections(task_id: int | None = None, level: int | None = None,
                    review_status: str = "", cls: str = "",
                    db: Session = Depends(get_db), _u=Depends(get_current_user)):
    q = db.query(Detection)
    if task_id:
        q = q.filter(Detection.task_id == task_id)
    if level:
        q = q.filter(Detection.level == level)
    if review_status:
        q = q.filter(Detection.review_status == review_status)
    if cls:
        q = q.filter(Detection.cls == cls)
    rows = q.order_by(Detection.level.desc(), desc(Detection.id)).limit(500).all()
    return [d.to_dict(db.get(Image, d.image_id)) for d in rows]


@router.get("/{pk}")
def get_detection(pk: int, db: Session = Depends(get_db), _u=Depends(get_current_user)):
    d = db.get(Detection, pk)
    if not d:
        raise HTTPException(404, "检测结果不存在")
    return d.to_dict(db.get(Image, d.image_id))


@router.post("/detect/image/{image_id}")
def detect_image(image_id: int, request: Request, conf: float = 0.35, iou: float = 0.45,
                 db: Session = Depends(get_db), user=Depends(require_perm("detect:trigger"))):
    img = db.get(Image, image_id)
    if not img:
        raise HTTPException(404, "影像不存在")
    if img.format == "MP4":
        raise HTTPException(400, "视频暂不支持逐帧推理（当前仅处理 JPEG/TIFF）")
    try:
        result = detect_pipeline.detect_one(db, img, conf, iou)
    except HTTPException:
        img.detect_status = "failed"
        db.commit()
        raise
    write_audit(db, user, "detect:image", img.filename, {"count": len(result)}, request)
    return {"image_id": image_id, "detections": result}


@router.post("/detect/task/{task_id}")
def detect_task(task_id: int, request: Request, conf: float = 0.35, iou: float = 0.45,
                db: Session = Depends(get_db), user=Depends(require_perm("detect:trigger"))):
    task = db.get(Task, task_id)
    if not task:
        raise HTTPException(404, "任务不存在")
    stat = detect_pipeline.detect_batch(db, task, conf, iou)
    write_audit(db, user, "detect:batch", task.code, stat, request)
    return stat
