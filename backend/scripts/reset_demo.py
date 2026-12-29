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
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sqlalchemy import text

from app.core.security import hash_password
from app.core.config import get_settings
from app.core.demo_accounts import DEMO_ACCOUNTS
from app.db import SessionLocal
from app.models import RefreshToken, User

BUSINESS_TABLES = [
    "video_job_frames", "video_inspection_jobs",
    "maintenance_manuals", "order_events", "work_orders", "review_submissions", "reviews", "assessments", "detections",
    "images", "tasks", "flight_routes", "devices", "roads",
    "model_versions", "audit_logs", "refresh_tokens",
]


def configured_demo_passwords() -> dict[str, str]:
    passwords = get_settings().demo_passwords
    missing = [role for role in DEMO_ACCOUNTS if not passwords.get(role)]
    if missing:
        raise SystemExit("缺少演示账号密码配置: " + ", ".join(missing))
    if len(set(passwords.values())) != len(passwords):
        raise SystemExit("五个演示账号必须使用不同密码")
    weak = [role for role, password in passwords.items()
            if len(password) < 12 or not any(c.isupper() for c in password)
            or not any(c.islower() for c in password)
            or not any(c.isdigit() for c in password)
            or password.isalnum()]
    if weak:
        raise SystemExit("演示账号密码需至少 12 位并包含大小写、数字和符号: " + ", ".join(weak))
    return passwords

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
            passwords = configured_demo_passwords()
            for role, account in DEMO_ACCOUNTS.items():
                username, real_name = account["username"], account["real_name"]
                u = db.query(User).filter(User.username == username).first()
                if not u:
                    u = User(username=username, role=role, status="active")
                    db.add(u)
                u.password_hash = hash_password(passwords[role])
                u.real_name = real_name
                u.role = role
                u.status = "active"
                u.must_change_password = False
            db.commit()
            print("已就绪独立演示账号（支持密码登录与开发环境快捷入口）：")
            for role, account in DEMO_ACCOUNTS.items():
                print(f"  {role:<9} {account['username']}")
        else:
            n = db.query(User).count()
            print(f"保留账号 {n} 个（未做改动）")
    finally:
        db.close()


if __name__ == "__main__":
    main()
