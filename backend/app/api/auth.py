"""登录 / 刷新 / 登出 / 当前用户 / 改密。"""
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.demo_accounts import DEMO_ACCOUNTS
from app.core.deps import clear_login_failure, get_current_user, is_locked, register_login_failure
from app.core.security import (
    create_access_token, hash_password, new_refresh_token, sha256_hex, verify_password,
)
from app.db import get_db
from app.models import RefreshToken, User
from app.schemas.auth import DemoLoginIn, LoginIn, PasswordIn, RefreshIn, TokenOut
from app.services.audit import write_audit

settings = get_settings()
router = APIRouter(prefix="/auth", tags=["认证"])


def _issue_tokens(db: Session, user: User, ip: str | None) -> tuple[str, str]:
    access = create_access_token(user.id, user.role)
    raw_refresh = new_refresh_token()
    db.add(RefreshToken(
        user_id=user.id,
        token_hash=sha256_hex(raw_refresh),
        expires_at=datetime.now(timezone.utc) + timedelta(days=settings.jwt_refresh_expire_days),
        ip=ip,
    ))
    return access, raw_refresh


@router.post("/login", response_model=TokenOut)
def login(body: LoginIn, request: Request, db: Session = Depends(get_db)):
    if is_locked(body.username):
        raise HTTPException(429, "登录失败次数过多，请 10 分钟后重试")
    user = db.query(User).filter(User.username == body.username).first()
    if not user or not verify_password(body.password, user.password_hash):
        locked = register_login_failure(body.username)
        write_audit(db, user, "login", body.username,
                    {"reason": "密码错误"}, request, result="failure")
        if locked:
            raise HTTPException(429, "登录失败次数过多，账号已锁定 10 分钟")
        raise HTTPException(401, "用户名或密码错误")
    if user.status != "active":
        write_audit(db, user, "login", user.username, {"reason": "账号已停用"},
                    request, result="failure")
        raise HTTPException(403, "账号已停用，请联系管理员")

    clear_login_failure(body.username)
    user.last_login_at = datetime.now()
    access, refresh = _issue_tokens(db, user, request.client.host if request.client else None)
    db.commit()
    write_audit(db, user, "login", user.username, None, request)
    return TokenOut(
        access_token=access, refresh_token=refresh,
        expires_in=settings.jwt_access_expire_min * 60,
    )


@router.post("/demo-login", response_model=TokenOut)
def demo_login(body: DemoLoginIn, request: Request, db: Session = Depends(get_db)):
    """Issue a real session for one fixed demo identity in an explicitly enabled safe environment."""
    if not settings.demo_login_available:
        raise HTTPException(404, "演示登录不可用")
    account = DEMO_ACCOUNTS[body.role]
    user = db.query(User).filter(User.username == account["username"]).first()
    if (not user or user.status != "active" or user.role != body.role
            or bool(user.must_change_password)):
        raise HTTPException(404, "演示登录不可用")

    user.last_login_at = datetime.now()
    access, refresh_token = _issue_tokens(db, user, request.client.host if request.client else None)
    db.commit()
    write_audit(db, user, "demo_login", user.username, {"role": body.role}, request)
    return TokenOut(
        access_token=access,
        refresh_token=refresh_token,
        expires_in=settings.jwt_access_expire_min * 60,
    )


@router.post("/refresh", response_model=TokenOut)
def refresh(body: RefreshIn, request: Request, db: Session = Depends(get_db)):
    token_hash = sha256_hex(body.refresh_token)
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    claimed = db.query(RefreshToken).filter(
        RefreshToken.token_hash == token_hash,
        RefreshToken.revoked.is_(False),
        RefreshToken.expires_at > now,
    ).update({RefreshToken.revoked: True}, synchronize_session=False)
    if claimed != 1:
        raise HTTPException(401, "刷新令牌无效或已过期，请重新登录")
    rec = db.query(RefreshToken).filter(RefreshToken.token_hash == token_hash).first()
    user = db.get(User, rec.user_id)
    if not user or user.status != "active":
        raise HTTPException(401, "用户不存在或已停用")
    access, new_refresh = _issue_tokens(db, user, request.client.host if request.client else None)
    db.commit()
    return TokenOut(
        access_token=access, refresh_token=new_refresh,
        expires_in=settings.jwt_access_expire_min * 60,
    )


@router.post("/logout")
def logout(body: RefreshIn, request: Request, db: Session = Depends(get_db)):
    """凭 refresh token 登出，不强制要求 access token（access 可能已过期）。"""
    rec = db.query(RefreshToken).filter(
        RefreshToken.token_hash == sha256_hex(body.refresh_token),
        RefreshToken.revoked.is_(False),
    ).first()
    user = db.get(User, rec.user_id) if rec else None
    if rec:
        rec.revoked = True
        db.commit()
    write_audit(db, user, "logout", user.username if user else "", request=request)
    return {"ok": True}


@router.get("/me")
def me(user: User = Depends(get_current_user)):
    return user.to_dict()


@router.put("/password")
def change_password(body: PasswordIn, user: User = Depends(get_current_user),
                    db: Session = Depends(get_db)):
    if not verify_password(body.old_password, user.password_hash):
        raise HTTPException(400, "原密码不正确")
    user.password_hash = hash_password(body.new_password)
    user.must_change_password = False
    db.query(RefreshToken).filter(
        RefreshToken.user_id == user.id, RefreshToken.revoked.is_(False)
    ).update({"revoked": True})
    db.commit()
    write_audit(db, user, "password:change", user.username)
    return {"ok": True}
