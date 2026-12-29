"""Fixed demo-account identities. Passwords are never part of this contract."""

DEMO_ACCOUNTS = {
    "admin": {"username": "demo_admin01", "real_name": "演示管理员", "password_setting": "demo_admin_password"},
    "operator": {"username": "operator01", "real_name": "张巡检", "password_setting": "demo_operator_password"},
    "reviewer": {"username": "reviewer01", "real_name": "李复核", "password_setting": "demo_reviewer_password"},
    "decision": {"username": "decision01", "real_name": "王决策", "password_setting": "demo_decision_password"},
    "viewer": {"username": "viewer01", "real_name": "赵查看", "password_setting": "demo_viewer_password"},
}
