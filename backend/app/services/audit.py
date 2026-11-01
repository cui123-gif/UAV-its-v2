"""审计日志写入：关键操作留痕，保留策略由 log_retention_months 参数控制。"""
import json
from datetime import datetime

from fastapi import Request
from sqlalchemy.orm import Session

from app.models import AuditLog, User


def write_audit(
    db: Session,
    user: User | None,
    action: str,
    target: str = "",
    detail: dict | None = None,
    request: Request | None = None,
    result: str = "success",
) -> None:
    ip = None
    if request is not None:
        ip = request.client.host if request.client else None
        if request.headers.get("x-forwarded-for"):
            ip = request.headers.get("x-forwarded-for", "").split(",")[0].strip()
    db.add(AuditLog(
        user_id=user.id if user else None,
        username=user.username if user else "system",
        action=action,
        target=target,
        detail=json.dumps(detail, ensure_ascii=False) if detail else None,
        ip=ip,
        result=result,
        created_at=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    ))
    db.commit()
