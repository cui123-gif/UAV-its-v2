"""系统管理：模型版本 / 系统参数 / 审计日志。"""
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel
from sqlalchemy import desc
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.deps import get_current_user, require_perm
from app.db import get_db
from app.models import AuditLog, ModelVersion, SysParam
from app.services import ai_client
from app.services.audit import write_audit

settings = get_settings()

models = APIRouter(prefix="/models", tags=["系统-模型"])
params = APIRouter(prefix="/params", tags=["系统-参数"])
logs = APIRouter(prefix="/logs", tags=["系统-日志"])


class ModelIn(BaseModel):
    name: str
    version: str
    file_path: str | None = None
    input_size: int = 640
    remark: str | None = None


@models.get("")
def list_models(db: Session = Depends(get_db), _u=Depends(require_perm("system:manage"))):
    return [m.to_dict() for m in db.query(ModelVersion).order_by(desc(ModelVersion.id)).all()]


@models.get("/health")
def model_health(_u=Depends(require_perm("system:manage"))):
    """探测 ai-service：无权重时返回 model_loaded=false，不伪造。"""
    try:
        return ai_client.health()
    except Exception as e:
        return {"model_loaded": False, "error": str(e)[:200]}


@models.post("")
def create_model(body: ModelIn, request: Request, db: Session = Depends(get_db),
                 user=Depends(require_perm("system:manage"))):
    m = ModelVersion(**body.model_dump())
    db.add(m)
    db.commit()
    db.refresh(m)
    write_audit(db, user, "model:create", m.name, body.model_dump(), request)
    return m.to_dict()


@models.post("/{pk}/activate")
def activate(pk: int, request: Request, db: Session = Depends(get_db),
             user=Depends(require_perm("system:manage"))):
    m = db.get(ModelVersion, pk)
    if not m:
        raise HTTPException(404, "模型版本不存在")
    db.query(ModelVersion).update({"is_active": 0})
    m.is_active = 1
    db.commit()
    write_audit(db, user, "model:activate", m.name, None, request)
    return m.to_dict()


@params.get("")
def list_params(db: Session = Depends(get_db), _u=Depends(require_perm("system:manage"))):
    return [p.to_dict() for p in db.query(SysParam).all()]


class ParamIn(BaseModel):
    param_value: str


@params.put("/{key}")
def set_param(key: str, body: ParamIn, request: Request, db: Session = Depends(get_db),
              user=Depends(require_perm("system:manage"))):
    p = db.get(SysParam, key)
    if not p:
        raise HTTPException(404, "参数不存在")
    old = p.param_value
    p.param_value = body.param_value
    p.updated_by = user.id
    p.updated_at = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    db.commit()
    write_audit(db, user, "param:update", key, {"from": old, "to": body.param_value}, request)
    return p.to_dict()


@logs.get("")
def list_logs(action: str = "", result: str = "", limit: int = Query(200, le=1000),
              db: Session = Depends(get_db), _u=Depends(require_perm("system:manage"))):
    q = db.query(AuditLog)
    if action:
        q = q.filter(AuditLog.action == action)
    if result:
        q = q.filter(AuditLog.result == result)
    rows = q.order_by(desc(AuditLog.id)).limit(limit).all()
    return [l.to_dict() for l in rows]


router = APIRouter()
router.include_router(models)
router.include_router(params)
router.include_router(logs)
