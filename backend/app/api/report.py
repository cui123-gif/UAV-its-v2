"""巡检报告：SQL 聚合统计 + xlsx 导出（不做任何数据伪造，无数据即空）。"""
from datetime import datetime
from urllib.parse import quote

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse
from io import BytesIO
from openpyxl import Workbook
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.core.deps import get_current_user, require_perm
from app.db import get_db
from app.models import Assessment, Detection, Image, Task, WorkOrder

router = APIRouter(prefix="/report", tags=["报告"])


def _query(db, task_id, start, end):
    q = db.query(Task)
    if task_id:
        q = q.filter(Task.id == task_id)
    day = func.coalesce(Task.planned_date, func.date(Task.started_at), func.date(Task.created_at))
    if start:
        q = q.filter(day >= start)
    if end:
        q = q.filter(day <= end)
    return q.order_by(Task.id.desc()).limit(200)


@router.get("/summary")
def summary(task_id: int | None = None, start: str | None = None, end: str | None = None,
            db: Session = Depends(get_db), _u=Depends(get_current_user)):
    tasks = _query(db, task_id, start, end).all()
    rows = []
    for t in tasks:
        dets = db.query(Detection).filter(Detection.task_id == t.id,
            (Detection.submission_status == "legacy") |
            ((Detection.submission_status == "submitted") & Detection.review_status.in_(("confirmed", "modified")))
        ).all()
        levels = {1: 0, 2: 0, 3: 0, 4: 0}
        for d in dets:
            if d.level:
                levels[d.level] = levels.get(d.level, 0) + 1
        img_cnt = db.query(func.count(Image.id)).filter(Image.task_id == t.id).scalar() or 0
        orders = db.query(WorkOrder).filter(
            WorkOrder.detection_id.in_([d.id for d in dets])).all() if dets else []
        rows.append({
            "task": t.to_dict(),
            "image_count": img_cnt,
            "detection_count": len(dets),
            "levels": levels,
            "order_count": len(orders),
            "closed_count": sum(1 for o in orders if o.status == "closed"),
        })
    total_det = sum(r["detection_count"] for r in rows)
    return {
        "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "task_count": len(rows),
        "total_detections": total_det,
        "rows": rows,
    }


@router.get("/export")
def export(task_id: int | None = None, start: str | None = None, end: str | None = None,
           db: Session = Depends(get_db), _u=Depends(require_perm("report:export"))):
    data = summary(task_id, start, end, db, _u)  # type: ignore[arg-type]
    if not data["rows"]:
        raise HTTPException(404, "所选范围内没有可导出的巡检数据")

    wb = Workbook()
    ws = wb.active
    ws.title = "巡检报告"
    ws.append(["任务编号", "任务名称", "状态", "影像数", "检出病害",
               "Ⅰ级", "Ⅱ级", "Ⅲ级", "Ⅳ级", "工单数", "已闭环"])
    for r in data["rows"]:
        t = r["task"]
        lv = r["levels"]
        ws.append([t["code"], t["name"], t["status"], r["image_count"], r["detection_count"],
                   lv.get(1, 0), lv.get(2, 0), lv.get(3, 0), lv.get(4, 0),
                   r["order_count"], r["closed_count"]])
    buf = BytesIO()
    wb.save(buf)
    buf.seek(0)
    fname = f"巡检报告_{datetime.now():%Y%m%d_%H%M%S}.xlsx"
    return StreamingResponse(
        buf,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f"attachment; filename*=UTF-8''{quote(fname)}"},
    )
