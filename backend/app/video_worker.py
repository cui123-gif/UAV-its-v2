"""Consume the persisted video queue in a separate process."""
import logging
import signal
from threading import Event
from time import monotonic
from uuid import uuid4

from sqlalchemy.exc import SQLAlchemyError

from app.core.config import get_settings
from app.core.diagnostics import configure_logging, request_id
from app.db import SessionLocal
from app.models import VideoInspectionJob
from app.services import ai_client
from app.services.video_inspection import expire_stalled_video_jobs, process_video_job

logger = logging.getLogger(__name__)


def run(stop: Event) -> None:
    timeout = get_settings().video_worker_timeout_seconds
    next_recovery = 0.0
    while not stop.is_set():
        try:
            with SessionLocal() as db:
                if monotonic() >= next_recovery:
                    expired = expire_stalled_video_jobs(db, timeout)
                    if expired:
                        logger.warning("video_jobs_expired", extra={"count": expired})
                    next_recovery = monotonic() + 15
                queued = db.query(VideoInspectionJob.id).filter_by(status="queued").order_by(
                    VideoInspectionJob.id,
                ).first()
            if queued is not None and ai_client.model_available():
                if not stop.is_set():
                    token = request_id.set(uuid4().hex)
                    try:
                        process_video_job(queued.id)
                    finally:
                        request_id.reset(token)
                continue
        except SQLAlchemyError as exc:
            logger.warning("video_worker_database_unavailable", extra={"error_type": type(exc).__name__})
        stop.wait(2)


def main() -> None:
    if not get_settings().video_worker_external:
        return
    configure_logging()
    stop = Event()
    for sig in (signal.SIGTERM, signal.SIGINT):
        signal.signal(sig, lambda *_: stop.set())
    logger.info("video_worker_started")
    run(stop)


if __name__ == "__main__":
    main()
