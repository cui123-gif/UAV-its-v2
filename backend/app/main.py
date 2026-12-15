"""FastAPI 应用入口。"""
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import inspect, text

from app.api import (
    ai, assessments, auth, base, dashboard, detections, images, meta, orders,
    report, reviews, system, tasks, users, video_inspections,
)
from app.core.config import get_settings
from app.db import Base, SessionLocal, engine
from app.seed import seed
from app.services.video_inspection import recover_interrupted_jobs

settings = get_settings()


def _ensure_schema() -> None:
    """轻量兼容迁移：create_all 不会给已存在的表补列，这里补齐新增字段。"""
    insp = inspect(engine)
    if not insp.has_table("detections"):
        return
    cols = {c["name"] for c in insp.get_columns("detections")}
    if "suspect" not in cols:
        with engine.begin() as conn:
            conn.execute(text(
                "ALTER TABLE detections ADD COLUMN suspect INTEGER NOT NULL DEFAULT 0"
            ))


@asynccontextmanager
async def lifespan(app: FastAPI):
    # 开发期建表；生产环境建议改由 Alembic 迁移管理
    Base.metadata.create_all(bind=engine)
    _ensure_schema()
    db = SessionLocal()
    try:
        seed(db)
        recover_interrupted_jobs(db)
    finally:
        db.close()
    yield


app = FastAPI(title="UAV-ITS 无人机巡检交通设施巡检系统",
              version="2.0.0", lifespan=lifespan)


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
          reviews.router, assessments.router, orders.router,
          system.router, report.router, video_inspections.router):
    app.include_router(r, prefix="/api")

app.mount("/uploads", StaticFiles(directory=str(settings.upload_path)), name="uploads")
