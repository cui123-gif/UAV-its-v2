"""用户管理（仅 admin）。"""
from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.deps import get_current_user, require_perm
from app.core.security import hash_password
from app.db import get_db
from app.models import RefreshToken, User
from app.schemas.user import ResetPasswordIn, UserIn, UserUpdate
from app.services.audit import write_audit

settings = get_settings()
router = APIRouter(prefix="/users", tags=["用户管理"])


@router.get("")
def list_users(keyword: str = "", role: str = "", status: str = "",
               db: Session = Depends(get_db), _u=Depends(require_perm("user:manage"))):
    q = db.query(User)
    if keyword:
        q = q.filter(User.username.contains(keyword) | User.real_name.contains(keyword))
    if role:
        q = q.filter(User.role == role)
    if status:
        q = q.filter(User.status == status)
    users = q.order_by(User.id).all()
    return [u.to_dict() for u in users]


@router.post("")
def create_user(body: UserIn, request: Request, db: Session = Depends(get_db),
                user=Depends(require_perm("user:manage"))):
    if db.query(User).filter(User.username == body.username).first():
        raise HTTPException(409, "用户名已存在")
    u = User(
        username=body.username, password_hash=hash_password(body.password),
        real_name=body.real_name, role=body.role, phone=body.phone, org=body.org,
        status="active", must_change_password=False,
    )
    db.add(u)
    db.commit()
    db.refresh(u)
    write_audit(db, user, "user:create", u.username, {"role": u.role}, request)
    return u.to_dict()


@router.put("/{uid}")
def update_user(uid: int, body: UserUpdate, request: Request,
                db: Session = Depends(get_db), user=Depends(require_perm("user:manage"))):
    u = db.get(User, uid)
    if not u:
        raise HTTPException(404, "用户不存在")
    if u.id == user.id and body.status == "disabled":
        raise HTTPException(400, "不能停用当前登录账号")
    for f in ("real_name", "role", "phone", "org", "status"):
        v = getattr(body, f)
        if v is not None:
            setattr(u, f, v)
    if u.status == "disabled":  # 停用即吊销会话
        db.query(RefreshToken).filter(
            RefreshToken.user_id == u.id, RefreshToken.revoked.is_(False)
        ).update({"revoked": True})
    db.commit()
    write_audit(db, user, "user:update", u.username, body.model_dump(exclude_none=True), request)
    return u.to_dict()


@router.put("/{uid}/password")
def reset_password(uid: int, body: ResetPasswordIn, request: Request,
                   db: Session = Depends(get_db), user=Depends(require_perm("user:manage"))):
    u = db.get(User, uid)
    if not u:
        raise HTTPException(404, "用户不存在")
    u.password_hash = hash_password(body.new_password)
    u.must_change_password = True
    db.query(RefreshToken).filter(
        RefreshToken.user_id == u.id, RefreshToken.revoked.is_(False)
    ).update({"revoked": True})
    db.commit()
    write_audit(db, user, "user:reset_password", u.username, None, request)
    return {"ok": True}


@router.delete("/{uid}")
def delete_user(uid: int, request: Request, db: Session = Depends(get_db),
                user=Depends(require_perm("user:manage"))):
    u = db.get(User, uid)
    if not u:
        raise HTTPException(404, "用户不存在")
    if u.id == user.id:
        raise HTTPException(400, "不能删除当前登录账号")
    db.delete(u)
    db.commit()
    write_audit(db, user, "user:delete", u.username, None, request)
    return {"ok": True}
