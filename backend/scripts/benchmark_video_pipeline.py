"""Measure decode -> batch HTTP inference -> boxes -> MP4 encode on a local video."""
import argparse
import time
from pathlib import Path

import cv2
import httpx

from app.services.video_annotation import BoxTracker, draw_detections


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("video", type=Path)
    parser.add_argument("--url", default="http://127.0.0.1:8000")
    parser.add_argument("--batch", type=int, default=4)
    parser.add_argument("--output", type=Path, default=Path(__file__).resolve().parents[2] /
                        "training_data" / "benchmark-annotated.mp4")
    args = parser.parse_args()
    capture = cv2.VideoCapture(str(args.video))
    if not capture.isOpened():
        raise SystemExit(f"Cannot open {args.video}")
    fps = float(capture.get(cv2.CAP_PROP_FPS) or 0) or 30.0
    writer = None
    tracker = BoxTracker()
    count = 0
    read_encode_seconds = 0.0
    inference_seconds = 0.0
    render_seconds = 0.0
    started = time.perf_counter()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    try:
        with httpx.Client(timeout=60, trust_env=False) as client:
            while True:
                phase = time.perf_counter()
                pending = []
                for _ in range(args.batch):
                    ok, frame = capture.read()
                    if not ok:
                        break
                    encoded, jpeg = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, 90])
                    if not encoded:
                        raise RuntimeError("JPEG encoding failed")
                    pending.append((frame, jpeg.tobytes()))
                if not pending:
                    break
                read_encode_seconds += time.perf_counter() - phase
                files = [("files", (f"frame-{index}.jpg", jpeg, "image/jpeg"))
                         for index, (_frame, jpeg) in enumerate(pending)]
                phase = time.perf_counter()
                response = client.post(f"{args.url}/detect-batch", files=files)
                response.raise_for_status()
                results = response.json()["results"]
                inference_seconds += time.perf_counter() - phase
                if len(results) != len(pending):
                    raise RuntimeError("Result count does not match frame count")
                phase = time.perf_counter()
                for (frame, _jpeg), detections in zip(pending, results):
                    if writer is None:
                        height, width = frame.shape[:2]
                        writer = cv2.VideoWriter(str(args.output), cv2.VideoWriter_fourcc(*"mp4v"),
                                                 fps, (width, height))
                        if not writer.isOpened():
                            raise RuntimeError("MP4 writer failed")
                    writer.write(draw_detections(frame, tracker.update(detections)))
                    count += 1
                render_seconds += time.perf_counter() - phase
    finally:
        capture.release()
        if writer is not None:
            writer.release()
    elapsed = time.perf_counter() - started
    if count == 0:
        raise SystemExit("Video contains no decodable frames")
    print(f"frames={count} fps={fps:.2f} elapsed={elapsed:.2f}s speed={count/elapsed:.2f}fps "
          f"video_duration={count/fps:.2f}s real_time_ratio={elapsed/(count/fps):.2f}x "
          f"read_encode={read_encode_seconds:.2f}s inference={inference_seconds:.2f}s "
          f"render={render_seconds:.2f}s")


if __name__ == "__main__":
    main()
