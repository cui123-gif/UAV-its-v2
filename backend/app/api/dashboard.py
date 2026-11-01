"""分角色工作台：待办队列 + 统计卡片 + 列表。

数据完全来自真实库，无数据时返回空列表（前端渲染空态），任何角色都不会看到假数据。
"""
from datetime import date, datetime, timedelta

from fastapi import APIRouter, Depends
from sqlalchemy import desc, func
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.constants import LEVELS, ROLE_INFO
from app.core.deps import get_current_user
from app.db import get_db
from app.models import (
    Assessment, AuditLog, Detection, Device, Image, OrderEvent, Road, Task,
    User, WorkOrder,
)
from app.services import ai_client

settings = get_settings()
router = APIRouter(prefix="/dashboard", tags=["工作台"])

def build_daily_series(rows: list[tuple], end: date, days: int = 7) -> dict:
    """Create a continuous date axis from real aggregate rows; missing dates are true zeros."""
    counts = {}
    for raw_day, count in rows:
        day = raw_day if isinstance(raw_day, date) else date.fromisoformat(str(raw_day))
        counts[day] = int(count)
    dates = [end - timedelta(days=offset) for offset in range(days - 1, -1, -1)]
    return {
        "key": "inspection_tasks", "name": "巡检任务趋势",
        "labels": [day.strftime("%m-%d") for day in dates],
        "values": [counts.get(day, 0) for day in dates], "unit": "项",
    }


@router.get("/todos")
def todos(db: Session = Depends(get_db), user=Depends(get_current_user)):
    items: list[dict] = []
    today = datetime.now().date()

    if user.role == "operator":
        pending = db.query(func.count(Task.id)).filter(Task.status == "pending").scalar() or 0
        running = db.query(Task).filter(Task.status.in_(["running", "paused"]))\
            .order_by(desc(Task.id)).limit(5).all()
        undetected = db.query(func.count(Image.id)).filter(
            Image.detect_status == "undetected").scalar() or 0
        if pending:
            items.append({"type": "task_pending", "title": "待执行任务", "count": pending,
                          "link": "/tasks"})
        for t in running:
            items.append({"type": "task_running", "title": f"执行中：{t.name}",
                          "count": 1, "link": f"/tasks/{t.id}",
                          "hint": f"进度 {t.progress_percent or 0}%"
                                  + (f" · 断点航点 {t.checkpoint_waypoint}" if t.checkpoint_waypoint else "")})
        if undetected:
            items.append({"type": "image_undetected", "title": "待检测影像", "count": undetected,
                          "link": "/images"})

    elif user.role == "reviewer":
        pend = db.query(func.count(Detection.id)).filter(
            Detection.review_status == "pending").scalar() or 0
        if pend:
            items.append({"type": "review_pending", "title": "待复核检测结果", "count": pend,
                          "link": "/review"})
        urgent = db.query(func.count(Detection.id)).filter(
            Detection.review_status == "pending", Detection.level >= 3).scalar() or 0
        if urgent:
            items.append({"type": "review_urgent", "title": "Ⅲ级及以上待复核", "count": urgent,
                          "link": "/review"})

    elif user.role == "decision":
        pend = db.query(func.count(WorkOrder.id)).filter(
            WorkOrder.status == "pending").scalar() or 0
        overdue = db.query(func.count(WorkOrder.id)).filter(
            WorkOrder.deadline < today, WorkOrder.status.notin_(["closed", "done"])
        ).scalar() or 0
        high = db.query(func.count(Detection.id)).filter(
            Detection.level >= 3, Detection.review_status.in_(["confirmed", "modified"])
        ).scalar() or 0
        if pend:
            items.append({"type": "order_pending", "title": "待审批工单", "count": pend, "link": "/orders"})
        if overdue:
            items.append({"type": "order_overdue", "title": "超期未闭环工单", "count": overdue, "link": "/orders"})
        if high:
            items.append({"type": "hazard_high", "title": "Ⅲ/Ⅳ 级未处置病害", "count": high,
                          "link": "/detections"})

    elif user.role == "admin":
        disabled = db.query(func.count(User.id)).filter(User.status == "disabled").scalar() or 0
        failed = db.query(func.count(AuditLog.id)).filter(
            AuditLog.result == "failure",
            AuditLog.created_at >= (datetime.now() - timedelta(days=1)).strftime("%Y-%m-%d %H:%M:%S"),
        ).scalar() or 0
        if disabled:
            items.append({"type": "user_disabled", "title": "停用账号", "count": disabled,
                          "link": "/system/users"})
        if failed:
            items.append({"type": "audit_anomaly", "title": "近24小时失败操作", "count": failed,
                          "link": "/system/logs"})
        try:
            health = ai_client.health()
            if not health.get("model_loaded"):
                items.append({"type": "model_not_loaded", "title": "AI 模型未加载(检测不可用)",
                              "count": 1, "link": "/system/models"})
        except Exception:
            items.append({"type": "ai_offline", "title": "AI 推理服务离线", "count": 1,
                          "link": "/system/models"})

    return {"role": user.role, "items": items}


@router.get("/stats")
def stats(db: Session = Depends(get_db), user=Depends(get_current_user)):
    cards: list[dict] = []
    tables: list[dict] = []

    def card(label, value, hint="", ctype=""):
        cards.append({"label": label, "value": value, "hint": hint, "type": ctype})

    role = user.role
    today = datetime.now().date()

    if role == "admin":
        total_users = db.query(func.count(User.id)).scalar() or 0
        by_role = dict(db.query(User.role, func.count(User.id)).group_by(User.role).all())
        ops_today = db.query(func.count(AuditLog.id)).filter(
            AuditLog.created_at >= datetime.now().strftime("%Y-%m-%d")).scalar() or 0
        failed = db.query(func.count(AuditLog.id)).filter(AuditLog.result == "failure").scalar() or 0
        card("系统用户", total_users, "5 类角色", "ok")
        card("今日操作", ops_today, "含登录/业务操作")
        card("异常操作", failed, "失败记录", "danger" if failed else "")
        try:
            h = ai_client.health()
            card("AI 模型", "已加载" if h.get("model_loaded") else "未加载",
                 h.get("model_path") or "未配置权重", "ok" if h.get("model_loaded") else "warn")
        except Exception:
            card("AI 模型", "服务离线", "ai-service 不可达", "danger")
        tables.append({
            "title": "角色分布",
            "columns": [{"prop": "role", "label": "角色"}, {"prop": "count", "label": "人数"}],
            "rows": [{"role": ROLE_INFO.get(r, {}).get("name", r), "count": c}
                     for r, c in by_role.items()],
            "empty_text": "暂无用户",
        })

    elif role == "operator":
        for status, label in [("pending", "待执行"), ("running", "执行中"),
                              ("paused", "暂停续飞"), ("completed", "已完成")]:
            card(f"{label}任务", db.query(func.count(Task.id)).filter(
                Task.status == status).scalar() or 0)
        card("影像总数", db.query(func.count(Image.id)).scalar() or 0,
             "待检测 " + str(db.query(func.count(Image.id)).filter(
                 Image.detect_status == "undetected").scalar() or 0))
        card("可用设备", db.query(func.count(Device.id)).filter(
            Device.status == "idle").scalar() or 0, "空闲状态")
        rows = db.query(Task).filter(Task.status.in_(["pending", "running", "paused"]))\
            .order_by(desc(Task.id)).limit(10).all()
        tables.append({
            "title": "我的任务队列",
            "columns": [{"prop": "code", "label": "任务编号"}, {"prop": "name", "label": "任务名称"},
                        {"prop": "status", "label": "状态"}, {"prop": "progress", "label": "进度"},
                        {"prop": "planned_date", "label": "计划日期"}],
            "rows": [{"id": t.id, "code": t.code, "name": t.name, "status": t.status,
                      "progress": f"{t.progress_percent or 0}%",
                      "planned_date": str(t.planned_date) if t.planned_date else ""} for t in rows],
            "empty_text": "暂无待执行任务，点击\"任务管理\"创建",
            "link": "/tasks",
        })

    elif role == "reviewer":
        pend = db.query(func.count(Detection.id)).filter(
            Detection.review_status == "pending").scalar() or 0
        reviewed_count = db.query(func.count(Detection.id)).filter(
            Detection.review_status.in_(["confirmed", "modified", "rejected", "false_positive"])
        ).scalar() or 0
        card("待复核", pend, "点击右侧进入复核工作台", "warn" if pend else "ok")
        card("已复核", reviewed_count, "累计处理")
        card("Ⅲ/Ⅳ 级待复核", db.query(func.count(Detection.id)).filter(
            Detection.review_status == "pending", Detection.level >= 3).scalar() or 0,
             "高危害优先", "danger")
        rows = db.query(Detection).filter(Detection.review_status == "pending")\
            .order_by(Detection.level.desc(), desc(Detection.id)).limit(10).all()
        tables.append({
            "title": "待复核队列（按危害等级降序）",
            "columns": [{"prop": "id", "label": "检测ID"}, {"prop": "cls", "label": "类别"},
                        {"prop": "level", "label": "等级"}, {"prop": "conf", "label": "置信度"}],
            "rows": [{"id": d.id, "cls": d.cls,
                      "level": LEVELS.get(d.level, {}).get("code", "-") if d.level else "-",
                      "conf": f"{float(d.conf):.2f}" if d.conf is not None else "-"} for d in rows],
            "empty_text": "当前没有待复核结果",
            "link": "/review",
        })

    elif role == "decision":
        lv = dict(db.query(Detection.level, func.count(Detection.id)).group_by(Detection.level).all())
        for l in (4, 3, 2, 1):
            card(f"{LEVELS[l]['code']}级（{LEVELS[l]['name']}）", lv.get(l, 0),
                 LEVELS[l]["action"], "danger" if l >= 3 else "")
        card("待审批工单", db.query(func.count(WorkOrder.id)).filter(
            WorkOrder.status == "pending").scalar() or 0)
        card("超期工单", db.query(func.count(WorkOrder.id)).filter(
            WorkOrder.deadline < today, WorkOrder.status.notin_(["closed", "done"])
        ).scalar() or 0, "需立即跟进", "danger")
        rows = db.query(WorkOrder).order_by(desc(WorkOrder.id)).limit(10).all()
        tables.append({
            "title": "工单跟踪",
            "columns": [{"prop": "code", "label": "工单号"}, {"prop": "title", "label": "标题"},
                        {"prop": "status", "label": "状态"}, {"prop": "priority", "label": "优先级"},
                        {"prop": "deadline", "label": "期限"}],
            "rows": [{"id": o.id, "code": o.code, "title": o.title, "status": o.status,
                      "priority": o.priority, "deadline": str(o.deadline) if o.deadline else ""}
                     for o in rows],
            "empty_text": "暂无工单",
            "link": "/orders",
        })

    else:  # viewer
        card("在册路段", db.query(func.count(Road.id)).scalar() or 0)
        card("累计影像", db.query(func.count(Image.id)).scalar() or 0)
        card("检出病害", db.query(func.count(Detection.id)).scalar() or 0)
        card("已闭环工单", db.query(func.count(WorkOrder.id)).filter(
            WorkOrder.status == "closed").scalar() or 0, "处置完成")
        rows = db.query(Task).filter(Task.status == "completed")\
            .order_by(desc(Task.ended_at)).limit(8).all()
        tables.append({
            "title": "最近完成的巡检任务",
            "columns": [{"prop": "code", "label": "任务编号"}, {"prop": "name", "label": "任务名称"},
                        {"prop": "image_count", "label": "影像数"},
                        {"prop": "ended_at", "label": "完成时间"}],
            "rows": [{"id": t.id, "code": t.code, "name": t.name, "image_count": t.image_count,
                      "ended_at": t.ended_at.strftime("%Y-%m-%d %H:%M") if t.ended_at else ""}
                     for t in rows],
            "empty_text": "暂无已完成任务",
            "link": "/report",
        })

    start = today - timedelta(days=6)
    daily_rows = db.query(func.date(Task.created_at), func.count(Task.id)).filter(
        Task.created_at >= datetime.combine(start, datetime.min.time())
    ).group_by(func.date(Task.created_at)).all()
    risk_rows = db.query(Assessment.level, func.count(Assessment.id)).filter(
        Assessment.level.isnot(None)
    ).group_by(Assessment.level).all()
    risk_counts = {int(level): int(count) for level, count in risk_rows if level is not None}

    return {
        "role": role,
        "role_name": ROLE_INFO.get(role, {}).get("name", role),
        "role_desc": ROLE_INFO.get(role, {}).get("desc", ""),
        "cards": cards,
        "tables": tables,
        "trends": [build_daily_series(daily_rows, today)],
        "distributions": [{
            "key": "risk_levels", "name": "最终评估等级",
            "items": [{"label": f"{LEVELS[level]['code']}级", "value": risk_counts.get(level, 0)}
                      for level in (1, 2, 3, 4)],
        }],
        "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    }
