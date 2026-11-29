"""请求依赖：当前用户解析、权限校验、登录失败限流。"""
import time

import jwt as pyjwt
from fastapi import Depends, HTTPException, Request
from sqlalchemy.orm import Session

from app.core.security import decode_access_token
from app.core.constants import ROLE_PERMS
from app.core.config import get_settings
from app.core.redis_client import get_redis, _key
from app.db import get_db
from app.models import User

LOCK_THRESHOLD = 5
LOCK_SECONDS = 600

_login_failures: dict[str, list] = {}


def register_login_failure(username: str) -> bool:
    """记录一次登录失败；返回 True 表示已被锁定。"""
    r = get_redis()
    if r is not None:
        key = _key(f"loginfail:{username}")
        count = r.incr(key)
        if count == 1:
            r.expire(key, LOCK_SECONDS)
        return count >= LOCK_THRESHOLD
    now = time.time()
    rec = _login_failures.get(username)
    if not rec or now - rec[1] > LOCK_SECONDS:
        rec = [0, now]
    rec[0] += 1
    rec[1] = now
    _login_failures[username] = rec
    return rec[0] >= LOCK_THRESHOLD


def clear_login_failure(username: str) -> None:
    _login_failures.pop(username, None)


def is_locked(username: str) -> bool:
    rec = _login_failures.get(username)
    return bool(rec) and time.time() - rec[1] <= LOCK_SECONDS and rec[0] >= LOCK_THRESHOLD


def _extract_token(request: Request) -> str:
    auth = request.headers.get("Authorization", "")
    if not auth.startswith("Bearer "):
        raise HTTPException(401, "未登录或令牌缺失")
    return auth[7:].strip()


def get_current_user(request: Request, db: Session = Depends(get_db)) -> User:
    token = _extract_token(request)
    try:
        payload = decode_access_token(token)
    except pyjwt.ExpiredSignatureError:
        raise HTTPException(401, "登录已过期，请刷新令牌或重新登录")
    except pyjwt.InvalidTokenError:
        raise HTTPException(401, "无效令牌")
    user = db.get(User, int(payload["sub"]))
    if not user or user.status != "active":
        raise HTTPException(401, "用户不存在或已停用")
    recovery_paths = {"/api/auth/me", "/api/auth/password", "/api/auth/logout"}
    if bool(user.must_change_password) and request.url.path not in recovery_paths:
        raise HTTPException(403, "请先修改初始密码")
    return user


def require_perm(perm: str):
    """接口级 RBAC 工厂：require_perm('task:write')。"""

    def checker(user: User = Depends(get_current_user)) -> User:
        if perm not in ROLE_PERMS.get(user.role, set()):
            raise HTTPException(403, f"当前角色（{user.role}）无此操作权限")
        return user

    return checker
