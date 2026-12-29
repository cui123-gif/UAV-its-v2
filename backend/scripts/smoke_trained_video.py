"""Exercise the real AI service and persisted video job in an isolated SQLite DB."""
import argparse
import json
import shutil
import tempfile
import time
from pathlib import Path
from types import SimpleNamespace

import cv2
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker

from app.api.video_inspections import _detail
from app.db import Base
from app.models import Task, VideoInspectionJob
from app.services import storage, video_inspection

SOURCE = Path(__file__).resolve().parents[2] / "training_data" / "drone-benchmark.mp4"


def main(source=SOURCE, output_path: Path | None = None):
    with tempfile.TemporaryDirectory(prefix="uav-trained-smoke-") as folder:
        root = Path(folder)
        private = root / "private"
        public = root / "public"
        private.mkdir(); public.mkdir()
        shutil.copy2(source, private / "drone-benchmark.mp4")
        settings = SimpleNamespace(video_private_path=private, upload_path=public,
                                   video_max_sampled_frames=900)
        video_inspection.settings = settings
        storage.settings = settings
        engine = create_engine("sqlite://", connect_args={"check_same_thread": False})
        Base.metadata.create_all(engine)
        Session = sessionmaker(bind=engine, expire_on_commit=False)
        sequence = {"id": 100}

        @event.listens_for(Session, "before_flush")
        def assign_ids(session, _ctx, _instances):
            for item in session.new:
                if hasattr(item, "id") and getattr(item, "id", None) is None:
                    sequence["id"] += 1
                    item.id = sequence["id"]

        with Session() as db:
            db.add(Task(id=1, code="BENCH", name="模型性能验证", status="running", image_count=0))
            db.add(VideoInspectionJob(id=2, task_id=1, filename="drone-benchmark.mp4",
                storage_path="drone-benchmark.mp4", video_format="MP4", size_bytes=source.stat().st_size,
                checksum="benchmark", status="queued", progress_percent=0,
                sample_interval_seconds=2.0))
            db.commit()
        started = time.perf_counter()
        video_inspection.process_video_job(2, session_factory=Session)
        elapsed = time.perf_counter() - started
        with Session() as db:
            job = db.get(VideoInspectionJob, 2)
            if job.status != "completed":
                raise RuntimeError(job.error_message)
            output = video_inspection.annotated_video_path(job)
            capture = cv2.VideoCapture(str(output))
            frames = int(capture.get(cv2.CAP_PROP_FRAME_COUNT))
            fps = float(capture.get(cv2.CAP_PROP_FPS))
            capture.release()
            detections = [item for result in _detail(db, job)["results"] for item in result["detections"]]
            if frames <= 0 or fps <= 0 or len(detections) != job.detection_count:
                raise RuntimeError("视频导出或检测详情不完整")
            if any(type(item["track_id"]) is not int or item["track_id"] <= 0 for item in detections):
                raise RuntimeError("视频检测未保存跟踪编号")
            if output_path:
                if output_path.exists():
                    raise FileExistsError(output_path)
                shutil.copy2(output, output_path)
            print(json.dumps({
                "status": job.status, "frames": frames, "fps": fps,
                "seconds": round(elapsed, 2), "processing_fps": round(frames / elapsed, 2),
                "positive_frames": job.positive_frames, "detections": job.detection_count,
                "unique_tracks_in_keyframes": len({item["track_id"] for item in detections}),
                "output_bytes": output.stat().st_size,
            }, ensure_ascii=False))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--video", type=Path, default=SOURCE)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    main(args.video, args.output)
