"""Liveness, readiness, and authenticated dependency diagnostics."""
from fastapi import APIRouter, Depends, Response
from sqlalchemy import func, select, text
from sqlalchemy.exc import SQLAlchemyError

from app.core.config import get_settings
from app.core.deps import require_perm
from app.db import SessionLocal
from app.models import VideoInspectionJob
from app.services import ai_client

router = APIRouter(tags=["系统"])


@router.get("/health/live")
def live():
    return {"ok": True}


@router.get("/health/ready")
def ready(response: Response):
    try:
        with SessionLocal() as db:
            db.execute(text("SELECT 1"))
    except SQLAlchemyError:
        response.status_code = 503
        return {"ok": False, "database": "unavailable"}
    return {"ok": True, "database": "ready"}


@router.get("/health/dependencies")
def dependencies(_user=Depends(require_perm("system:manage"))):
    settings = get_settings()
    redis_status = "not_configured"
    if settings.redis_url:
        from redis import Redis
        from redis.exceptions import RedisError

        try:
            with Redis.from_url(settings.redis_url, socket_timeout=1, socket_connect_timeout=1,
                                retry_on_timeout=False) as client:
                redis_status = "ready" if client.ping() else "unavailable"
        except (RedisError, ValueError):
            redis_status = "unavailable"
    with SessionLocal() as db:
        jobs = dict(db.execute(select(VideoInspectionJob.status, func.count()).group_by(
            VideoInspectionJob.status,
        )).all())
    return {"redis": redis_status, "ai_model": "ready" if ai_client.model_available() else "unavailable",
            "video_worker_mode": "external" if settings.video_worker_external else "inline",
            "video_jobs": {state: jobs.get(state, 0) for state in (
                "queued", "processing", "retrying", "completed", "failed",
            )}}
