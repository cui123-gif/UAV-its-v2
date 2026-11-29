"""系统管理：模型版本 / 系统参数 / 审计日志。"""
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field
from sqlalchemy import desc
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.pagination import page_params, page_payload
from app.core.config import get_settings
from app.core.deps import get_current_user, require_perm
from app.db import get_db
from app.models import AuditLog, ModelVersion, SysParam
from app.services import ai_client
from app.services.audit import write_audit
from app.services.log_retention import purge_expired
from app.services.params import catalog as param_catalog
from app.services.params import invalidate_cache as invalidate_param_cache
from app.services.params import normalize as normalize_param

settings = get_settings()

models = APIRouter(prefix="/models", tags=["系统-模型"])
params = APIRouter(prefix="/params", tags=["系统-参数"])
logs = APIRouter(prefix="/logs", tags=["系统-日志"])


class ModelIn(BaseModel):
    name: str
    version: str
    file_path: str | None = None
    artifact_sha256: str = Field(pattern=r"^[a-fA-F0-9]{64}$")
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
    values = body.model_dump()
    values["artifact_sha256"] = body.artifact_sha256.lower()
    m = ModelVersion(**values)
    db.add(m)
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        if db.query(ModelVersion.id).filter_by(artifact_sha256=values["artifact_sha256"]).first():
            raise HTTPException(409, "此权重校验值已登记") from exc
        raise
    write_audit(db, user, "model:create", f"model#{m.id}", values, request)
    return m.to_dict()


@models.post("/{pk}/activate")
def activate(pk: int, request: Request, db: Session = Depends(get_db),
             user=Depends(get_current_user)):
    target = f"model#{pk}"
    try:
        require_perm("system:manage")(user)
    except HTTPException:
        write_audit(db, user, "model:activate", target, {"role": user.role}, request, result="denied")
        raise

    versions = db.query(ModelVersion).order_by(ModelVersion.id).with_for_update().all()
    m = next((version for version in versions if version.id == pk), None)
    if not m:
        raise HTTPException(404, "模型版本不存在")
    runtime = model_health(user)
    runtime_sha256 = (runtime.get("model") or {}).get("sha256") if runtime.get("model_loaded") else None
    previous = next((version for version in versions if version.is_active), None)
    detail = {
        "artifact_sha256": m.artifact_sha256,
        "runtime_sha256": runtime_sha256,
        "previous_model_version_id": previous.id if previous else None,
        "previous_sha256": previous.artifact_sha256 if previous else None,
    }
    if not m.artifact_sha256 or runtime_sha256 != m.artifact_sha256:
        write_audit(db, user, "model:activate", target, detail, request, result="failure")
        raise HTTPException(409, "运行中的主模型未加载或权重校验值与台账不一致")

    for version in versions:
        version.is_active = int(version.id == pk)
    write_audit(db, user, "model:activate", target, detail, request)
    return m.to_dict()


@params.get("")
def list_params(db: Session = Depends(get_db), _u=Depends(require_perm("system:manage"))):
    """参数台账：含区间、单位、生效范围与当前生效值来源。"""
    return param_catalog(db)


class ParamIn(BaseModel):
    param_value: str


@params.put("/{key}")
def set_param(key: str, body: ParamIn, request: Request, db: Session = Depends(get_db),
              user=Depends(require_perm("system:manage"))):
    p = db.get(SysParam, key)
    if not p:
        raise HTTPException(404, "参数不存在")
    try:
        value = normalize_param(key, body.param_value)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    old = p.param_value
    p.param_value = value
    p.updated_by = user.id
    p.updated_at = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    invalidate_param_cache(key)
    write_audit(db, user, "param:update", key, {"from": old, "to": value}, request)
    return p.to_dict()


@logs.get("")
def list_logs(action: str = "", result: str = "", limit: int = Query(200, le=1000),
              params=Depends(page_params), db: Session = Depends(get_db),
              _u=Depends(require_perm("system:manage"))):
    q = db.query(AuditLog)
    if action:
        q = q.filter(AuditLog.action == action)
    if result:
        q = q.filter(AuditLog.result == result)
    return page_payload(q.order_by(desc(AuditLog.id)), params,
                        lambda rows: [l.to_dict() for l in rows], legacy_limit=limit)


@logs.post("/purge")
def purge_logs(request: Request, db: Session = Depends(get_db),
               user=Depends(require_perm("system:manage"))):
    """按 log_retention_months 立即清理超期审计日志，删除数量进审计。"""
    result = purge_expired(db)
    write_audit(db, user, "log:purge", "audit_logs", result, request)
    return result


router = APIRouter()
router.include_router(models)
router.include_router(params)
router.include_router(logs)
