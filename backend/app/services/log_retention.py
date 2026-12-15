"""审计日志保留期清理：按 log_retention_months 真正删除超期记录。"""
from datetime import datetime

from sqlalchemy.orm import Session

from app.models import AuditLog
from app.services import params


def retention_cutoff(db: Session, months: int | None = None) -> tuple[str, int]:
    months = int(months or params.number(db, "log_retention_months")
                 or params.spec_of("log_retention_months")["default"])
    now = datetime.now()
    total = now.year * 12 + (now.month - 1) - months
    year, month = divmod(total, 12)
    return datetime(year, month + 1, 1).strftime("%Y-%m-%d %H:%M:%S"), months


def purge_expired(db: Session, months: int | None = None) -> dict:
    cutoff, used_months = retention_cutoff(db, months)
    deleted = db.query(AuditLog).filter(AuditLog.created_at < cutoff).delete(
        synchronize_session=False)
    db.commit()
    return {"deleted": deleted, "months": used_months, "cutoff": cutoff}
