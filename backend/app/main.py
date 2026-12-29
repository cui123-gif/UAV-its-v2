"""FastAPI 应用入口。"""
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse
from sqlalchemy import inspect, text

from app.api import (
    ai, assessments, auth, base, dashboard, detections, images, maintenance, media, meta, orders,
    report, reviews, system, tasks, users, video_inspections,
)
from app.core.config import get_settings
from app.db import Base, SessionLocal, engine
from app.seed import seed
from app.services.log_retention import purge_expired
from app.services.video_inspection import recover_interrupted_jobs
from app.core.diagnostics import configure_logging, log_request
from app.api import diagnostics

settings = get_settings()


def _ensure_schema() -> None:
    """轻量兼容迁移：create_all 不会给已存在的表补列，这里补齐新增字段。"""
    insp = inspect(engine)
    if not insp.has_table("detections"):
        return
    cols = {c["name"] for c in insp.get_columns("detections")}
    additions = {
        "submission_status": "VARCHAR(20) NOT NULL DEFAULT 'legacy'",
        "submission_batch_id": "BIGINT",
        "submitted_by": "BIGINT",
        "submitted_at": "DATETIME",
        "return_reason": "VARCHAR(500)",
    }
    with engine.begin() as conn:
        for name, ddl in additions.items():
            if name not in cols:
                conn.execute(text(f"ALTER TABLE detections ADD COLUMN {name} {ddl}"))
    if "suspect" not in cols:
        with engine.begin() as conn:
            conn.execute(text(
                "ALTER TABLE detections ADD COLUMN suspect INTEGER NOT NULL DEFAULT 0"
            ))


@asynccontextmanager
async def lifespan(app: FastAPI):
    configure_logging()
    # 生产结构由 alembic upgrade head 管理，应用不再隐式建表
    if settings.app_env.strip().lower() != "prod":
        Base.metadata.create_all(bind=engine)
        _ensure_schema()
    db = SessionLocal()
    try:
        seed(db)
        if not settings.video_worker_external:
            recover_interrupted_jobs(db)
        purge_expired(db)  # 审计日志按 log_retention_months 滚动清理
    finally:
        db.close()
    yield


app = FastAPI(title="UAV-ITS 无人机巡检交通设施巡检系统",
              version="2.0.0", lifespan=lifespan)
app.middleware("http")(log_request)
app.include_router(diagnostics.router, prefix="/api")


@app.exception_handler(HTTPException)
async def http_exc_handler(_request: Request, exc: HTTPException):
    return JSONResponse(
        status_code=exc.status_code,
        content={"detail": exc.detail, "code": exc.status_code, "ok": False},
    )


@app.get("/api/health", tags=["系统"])
def health():
    return {
        "ok": True,
        "service": "uav-its-backend",
        "version": "2.0.0",
        "env": settings.app_env,
        "capabilities": {"demo_login": settings.demo_login_available},
    }


for r in (auth.router, users.router, meta.router, dashboard.router, ai.router,
          base.router, tasks.router, images.router, detections.router,
          reviews.router, assessments.router, maintenance.router, orders.router,
          system.router, report.router, video_inspections.router):
    app.include_router(r, prefix="/api")

app.include_router(media.router)
