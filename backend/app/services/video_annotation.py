"""Associate YOLO detections across frames and render tracking IDs."""
from dataclasses import dataclass
from math import hypot

import cv2


BBox = tuple[float, float, float, float]
MAX_MISSED_FRAMES = 10


def _iou(a, b):
    ax, ay, aw, ah = a
    bx, by, bw, bh = b
    overlap = max(0, min(ax + aw, bx + bw) - max(ax, bx)) * max(0, min(ay + ah, by + bh) - max(ay, by))
    return overlap / (aw * ah + bw * bh - overlap) if overlap else 0.0


@dataclass
class _Track:
    cls: str
    bbox: BBox
    velocity_x: float = 0.0
    velocity_y: float = 0.0
    missed: int = 0

    def score(self, bbox: BBox) -> float:
        last_x, last_y, last_w, last_h = self.bbox
        gap = self.missed + 1
        predicted_x = last_x + self.velocity_x * gap
        predicted_y = last_y + self.velocity_y * gap
        x, y, w, h = bbox
        if min(last_w, last_h, w, h) <= 0:
            return 0.0
        overlap = _iou((predicted_x, predicted_y, last_w, last_h), bbox)
        if overlap >= 0.25:
            return 0.5 + overlap / 2
        width_similarity = min(w, last_w) / max(w, last_w)
        height_similarity = min(h, last_h) / max(h, last_h)
        dx = (x + w / 2 - predicted_x - last_w / 2) / max(w, last_w)
        dy = (y + h / 2 - predicted_y - last_h / 2) / max(h, last_h)
        distance = hypot(dx, dy)
        if min(width_similarity, height_similarity) >= 0.5 and distance <= 0.8:
            return (1 - distance) / 2
        return 0.0

    def observe(self, bbox: BBox) -> None:
        last_x, last_y, last_w, last_h = self.bbox
        x, y, w, h = bbox
        gap = self.missed + 1
        self.velocity_x = (x + w / 2 - last_x - last_w / 2) / gap
        self.velocity_y = (y + h / 2 - last_y - last_h / 2) / gap
        self.bbox = bbox
        self.missed = 0


class BoxTracker:
    """A job-local tracker with motion prediction and class-aware association."""

    def __init__(self):
        self.next_id = 1
        self.active: dict[int, _Track] = {}

    def update(self, detections: list[dict]) -> list[dict]:
        boxes = [tuple(item["bbox"]) for item in detections]
        candidates: list[tuple[float, int, int]] = []
        for index, detection in enumerate(detections):
            for track_id, track in self.active.items():
                if track.cls != detection["cls"]:
                    continue
                score = track.score(boxes[index])
                if score > 0:
                    candidates.append((score, track_id, index))

        # Associate the strongest pairs across the whole frame first.
        matches: dict[int, int] = {}
        used: set[int] = set()
        for _, track_id, index in sorted(candidates, key=lambda candidate: -candidate[0]):
            if track_id not in used and index not in matches:
                matches[index] = track_id
                used.add(track_id)

        next_active: dict[int, _Track] = {}
        for track_id, track in self.active.items():
            if track_id not in used and track.missed < MAX_MISSED_FRAMES:
                track.missed += 1
                next_active[track_id] = track
        tracked = []
        for index, detection in enumerate(detections):
            track_id = matches.get(index)
            if track_id is None:
                track_id = self.next_id
                self.next_id += 1
                track = _Track(detection["cls"], boxes[index])
            else:
                track = self.active[track_id]
                track.observe(boxes[index])
            next_active[track_id] = track
            tracked.append({**detection, "track_id": track_id})
        self.active = next_active
        return tracked


def draw_detections(frame, detections):
    """Return a frame with boxes, confidence and tracking IDs."""
    result = frame.copy()
    height, width = result.shape[:2]
    for detection in detections:
        x, y, w, h = detection["bbox"]
        x1, y1 = round(x * width), round(y * height)
        x2, y2 = round((x + w) * width), round((y + h) * height)
        color = (0, 190, 255)
        cv2.rectangle(result, (x1, y1), (x2, y2), color, 2)
        label = f'{detection["cls"]} #{detection["track_id"]} {detection["conf"]:.2f}'
        text_y = max(15, y1 - 5)
        cv2.putText(result, label, (max(0, x1), text_y), cv2.FONT_HERSHEY_SIMPLEX,
                    0.5, color, 1, cv2.LINE_AA)
    return result
