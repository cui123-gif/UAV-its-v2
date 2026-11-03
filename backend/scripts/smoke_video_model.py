"""End-to-end local smoke test using the upstream model's public sample image."""
import sys
import tempfile
import time
from pathlib import Path
from urllib.request import urlopen

import cv2
import httpx
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.core.config import get_settings  # noqa: E402

SAMPLE_URL = "https://vivekvagale.github.io/road-hazard/samples/01.jpg"
BASE_URL = "http://127.0.0.1:9000/api"


def main() -> None:
    frame = cv2.imdecode(np.frombuffer(urlopen(SAMPLE_URL, timeout=20).read(), np.uint8), cv2.IMREAD_COLOR)
    if frame is None:
        raise RuntimeError("公开样例图像无法解码")
    height, width = frame.shape[:2]
    with tempfile.TemporaryDirectory(prefix="uav-video-smoke-") as folder:
        video_path = Path(folder) / "road_damage_sample.mp4"
        writer = cv2.VideoWriter(str(video_path), cv2.VideoWriter_fourcc(*"mp4v"), 10, (width, height))
        if not writer.isOpened():
            raise RuntimeError("本机 OpenCV 无法编码 MP4")
        for _ in range(20):
            writer.write(frame)
        writer.release()
        with httpx.Client(base_url=BASE_URL, timeout=60, trust_env=False) as client:
            login = client.post("/auth/login", json={
                "username": "operator01", "password": get_settings().demo_operator_password,
            })
            login.raise_for_status()
            client.headers["Authorization"] = f"Bearer {login.json()['access_token']}"
            task = client.post("/tasks", json={"name": "模型联调 · 公开道路样例", "description": SAMPLE_URL})
            task.raise_for_status()
            task_id = task.json()["id"]
            with video_path.open("rb") as file:
                response = client.post("/video-inspections", files={"file": (video_path.name, file, "video/mp4")},
                                       data={"task_id": str(task_id), "sample_interval_seconds": "0.5"})
            response.raise_for_status()
            job_id = response.json()["id"]
            for _ in range(60):
                detail = client.get(f"/video-inspections/{job_id}")
                detail.raise_for_status()
                job = detail.json()
                if job["status"] in ("completed", "failed"):
                    print({"task_id": task_id, "job_id": job_id, "status": job["status"],
                           "sampled_frames": job["sampled_frames"], "positive_frames": job["positive_frames"],
                           "detection_count": job["detection_count"], "error": job.get("error_message")})
                    if job["status"] != "completed" or not job["results"]:
                        raise RuntimeError("视频检测未生成真实阳性帧")
                    print("first_result_classes:", [d["cls"] for d in job["results"][0]["detections"]])
                    return
                time.sleep(1)
            raise TimeoutError(f"视频任务 {job_id} 未在 60 秒内结束")


if __name__ == "__main__":
    main()
