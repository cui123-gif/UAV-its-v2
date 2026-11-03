"""YOLO11 road-damage preprocessing and postprocessing."""
from dataclasses import dataclass

import cv2
import numpy as np

CLASSES = ["longitudinal_crack", "transverse_crack", "alligator_crack", "pothole"]


class UnsupportedOutputLayout(ValueError):
    pass


@dataclass(frozen=True)
class LetterboxMeta:
    width: int
    height: int
    size: int
    scale: float
    pad_x: int
    pad_y: int


def letterbox(frame: np.ndarray, size: int = 640) -> tuple[np.ndarray, LetterboxMeta]:
    height, width = frame.shape[:2]
    if not height or not width:
        raise ValueError("空图像")
    scale = min(size / width, size / height)
    resized_w, resized_h = round(width * scale), round(height * scale)
    pad_x, pad_y = (size - resized_w) // 2, (size - resized_h) // 2
    canvas = np.full((size, size, 3), 114, dtype=np.uint8)
    canvas[pad_y:pad_y + resized_h, pad_x:pad_x + resized_w] = cv2.resize(
        frame, (resized_w, resized_h), interpolation=cv2.INTER_LINEAR)
    tensor = cv2.cvtColor(canvas, cv2.COLOR_BGR2RGB).transpose(2, 0, 1)
    return np.ascontiguousarray(tensor[None], dtype=np.float32) / 255, LetterboxMeta(
        width, height, size, scale, pad_x, pad_y)


def decode_yolo_output(output: np.ndarray, meta: LetterboxMeta,
                       classes: list[str] = CLASSES, conf: float = 0.35,
                       iou: float = 0.45) -> list[dict]:
    preds = np.asarray(output)
    if preds.ndim == 3 and preds.shape[0] == 1:
        preds = preds[0]
    if preds.ndim != 2:
        raise UnsupportedOutputLayout(f"不支持的模型输出形状：{preds.shape}")
    columns = 4 + len(classes)
    if preds.shape[0] == columns and preds.shape[1] != columns:
        preds = preds.T
    if preds.shape[1] != columns:
        raise UnsupportedOutputLayout(f"模型类别/输出形状不匹配：{preds.shape}")
    if not np.isfinite(preds).all():
        raise UnsupportedOutputLayout("模型输出包含非有限数值")
    candidates = []
    for row in preds:
        label = int(np.argmax(row[4:]))
        score = float(row[4 + label])
        if score < conf:
            continue
        cx, cy, bw, bh = map(float, row[:4])
        x1 = max(0., min(float(meta.width), (cx - bw / 2 - meta.pad_x) / meta.scale))
        y1 = max(0., min(float(meta.height), (cy - bh / 2 - meta.pad_y) / meta.scale))
        x2 = max(0., min(float(meta.width), (cx + bw / 2 - meta.pad_x) / meta.scale))
        y2 = max(0., min(float(meta.height), (cy + bh / 2 - meta.pad_y) / meta.scale))
        if x2 <= x1 or y2 <= y1:
            continue
        candidates.append((label, score, x1, y1, x2, y2))
    kept = []
    for candidate in sorted(candidates, key=lambda item: item[1], reverse=True):
        label, score, x1, y1, x2, y2 = candidate
        duplicate = False
        for old in kept:
            if old[0] != label:
                continue
            ox1, oy1, ox2, oy2 = old[2:]
            intersection = max(0, min(x2, ox2) - max(x1, ox1)) * max(0, min(y2, oy2) - max(y1, oy1))
            union = (x2-x1)*(y2-y1) + (ox2-ox1)*(oy2-oy1) - intersection
            if union and intersection / union > iou:
                duplicate = True
                break
        if not duplicate:
            kept.append(candidate)
    return [{"cls": classes[label], "category": "B", "conf": round(score, 4),
             "bbox": [round(x1/meta.width, 4), round(y1/meta.height, 4),
                      round((x2-x1)/meta.width, 4), round((y2-y1)/meta.height, 4)],
             "area": round((x2-x1)*(y2-y1)/(meta.width*meta.height), 4)}
            for label, score, x1, y1, x2, y2 in kept]
