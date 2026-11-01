"""首次启动初始化：全系统唯一 seed —— 创建唯一管理员账号 + 默认系统参数。

除本文件外，系统不得注入任何业务数据（路段/任务/影像/检测结果一律由用户在界面录入）。
"""
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import hash_password
from app.core.config import get_settings
from app.models import ModelVersion, SysParam, User
from app.services.audit import write_audit

settings = get_settings()

DEFAULT_ADMIN = {"username": "admin", "password": "Admin@uav123"}

DEFAULT_PARAMS = {
    "conf_threshold": ("0.35", "AI 检测置信度阈值"),
    "iou_threshold": ("0.45", "NMS 交并比阈值"),
    "image_max_mb": (str(settings.image_max_mb), "单张影像上传上限(MB)"),
    "log_retention_months": ("6", "操作日志保留月数"),
    "level_review_required": ("3", "该等级及以上必须人工复核"),
}


def seed(db: Session) -> None:
    # 1) 唯一管理员
    if db.scalar(select(User).limit(1)) is None:
        admin = User(
            username=DEFAULT_ADMIN["username"],
            password_hash=hash_password(DEFAULT_ADMIN["password"]),
            real_name="系统管理员",
            role="admin",
            status="active",
            must_change_password=True,
            org="管养单位信息中心",
        )
        db.add(admin)
        db.commit()
        write_audit(db, admin, "system:init", "admin",
                    {"msg": "创建初始管理员，首次登录强制改密"})

    # 2) 默认系统参数（不覆盖已存在值）
    for key, (value, desc) in DEFAULT_PARAMS.items():
        if db.get(SysParam, key) is None:
            db.add(SysParam(param_key=key, param_value=value, description=desc))
    db.commit()
