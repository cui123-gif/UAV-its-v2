"""重置为"干净初始状态"：清空所有业务数据，只保留账号。

- 业务数据（路段/任务/影像/检测/复核/评估/工单/日志）全部清空 —— 真实系统从空库开始，
  所有业务数据必须由用户在界面录入或由真实推理产生。
- 账号：确保 admin 存在；可选创建 5 个演示账号（每角色一个）用于体验角色差异，
  这些不是业务数据，随时可在「用户管理」删除。

用法：
    .venv/Scripts/python.exe scripts/reset_demo.py              # 清空业务数据 + 保留账号
    .venv/Scripts/python.exe scripts/reset_demo.py --accounts   # 同时创建/重置演示账号
    .venv/Scripts/python.exe scripts/reset_demo.py --purge-users  # 额外删除演示账号以外的账号
"""
import os
import secrets
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sqlalchemy import text

from app.core.security import hash_password
from app.core.demo_accounts import DEMO_ACCOUNTS
from app.db import SessionLocal
from app.models import RefreshToken, User

BUSINESS_TABLES = [
    "order_events", "work_orders", "reviews", "assessments", "detections",
    "images", "tasks", "flight_routes", "devices", "roads",
    "model_versions", "audit_logs", "refresh_tokens",
]

def main():
    with_accounts = "--accounts" in sys.argv
    purge_users = "--purge-users" in sys.argv
    db = SessionLocal()
    try:
        if purge_users:
            keep = {item["username"] for item in DEMO_ACCOUNTS.values()} | {"admin"}
            removed = 0
            for u in db.query(User).filter(~User.username.in_(keep)).all():
                db.query(RefreshToken).filter(RefreshToken.user_id == u.id).delete()
                db.delete(u)
                removed += 1
            db.commit()
            print(f"已删除演示账号以外的账号 {removed} 个")
        db.execute(text("SET FOREIGN_KEY_CHECKS = 0"))
        for t in BUSINESS_TABLES:
            db.execute(text(f"TRUNCATE TABLE {t}"))
        db.execute(text("SET FOREIGN_KEY_CHECKS = 1"))
        db.commit()
        print("已清空业务数据：", ", ".join(BUSINESS_TABLES))

        if with_accounts:
            for role, account in DEMO_ACCOUNTS.items():
                username, real_name = account["username"], account["real_name"]
                u = db.query(User).filter(User.username == username).first()
                if not u:
                    u = User(username=username, role=role, status="active")
                    db.add(u)
                    u.password_hash = hash_password(secrets.token_urlsafe(32))
                u.real_name = real_name
                u.role = role
                u.status = "active"
                u.must_change_password = False
            db.commit()
            print("已就绪独立演示账号（仅通过快捷角色入口登录，不公开密码）：")
            for role, account in DEMO_ACCOUNTS.items():
                print(f"  {role:<9} {account['username']}")
        else:
            n = db.query(User).count()
            print(f"保留账号 {n} 个（未做改动）")
    finally:
        db.close()


if __name__ == "__main__":
    main()
