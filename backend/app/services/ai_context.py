"""Build a bounded, factual task context for report generation."""
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.core.constants import CATEGORIES, LEVELS
from app.models import Detection, Task, WorkOrder


def build_report_context(db: Session, task_id: int) -> dict:
    task = db.get(Task, task_id)
    if not task:
        raise LookupError("巡检任务不存在")

    detection_total = db.query(func.count(Detection.id)).filter(Detection.task_id == task_id).scalar() or 0
    detection_rows = db.query(Detection).filter(Detection.task_id == task_id).order_by(Detection.id).limit(50).all()
    level_rows = db.query(Detection.level, func.count(Detection.id)).filter(
        Detection.task_id == task_id
    ).group_by(Detection.level).all()
    order_query = db.query(WorkOrder).join(Detection, WorkOrder.detection_id == Detection.id).filter(
        Detection.task_id == task_id
    ).order_by(WorkOrder.id)
    order_total = order_query.count()
    order_rows = order_query.limit(20).all()

    detections = []
    for row in detection_rows:
        category = next((item for item in CATEGORIES.values() if item["cls"] == row.cls), None)
        level = LEVELS.get(row.level or 0, {})
        detections.append({
            "id": row.id,
            "class": row.cls,
            "class_name": category["name"] if category else row.cls,
            "confidence": float(row.conf) if row.conf is not None else None,
            "level": level.get("code"),
            "level_name": level.get("name"),
            "review_status": row.review_status,
        })
    orders = [{
        "id": row.id, "code": row.code, "title": row.title,
        "priority": row.priority, "status": row.status,
        "deadline": str(row.deadline) if row.deadline else None,
    } for row in order_rows]
    return {
        "summary": {
            "task_id": task.id, "task_code": task.code, "task_name": task.name,
            "task_status": task.status, "image_count": task.image_count,
            "detection_count": detection_total, "order_count": order_total,
            "levels": {LEVELS[level]["code"]: count for level, count in level_rows if level in LEVELS},
        },
        "detections": detections,
        "orders": orders,
        "truncated": {"detections": detection_total > 50, "orders": order_total > 20},
        "level_guide": {item["code"]: item["name"] for item in LEVELS.values()},
    }
