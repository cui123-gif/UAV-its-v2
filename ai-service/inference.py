"""YOLO 道路病害预处理 / 后处理（4 类，支持切片推理）。

类别顺序必须与训练时 names 一致：
    0 longitudinal_crack 纵向裂缝
    1 transverse_crack   横向裂缝
    2 alligator_crack    网裂
    3 pothole            坑槽
"""
from dataclasses import dataclass

import cv2
import numpy as np

CLASSES = ["longitudinal_crack", "transverse_crack", "alligator_crack", "pothole"]

# 分类别置信度：裂缝目标细长、容易被整体置信度拉低，单独放宽
DEFAULT_CLASS_CONF = {
    "longitudinal_crack": 0.15,
    "transverse_crack": 0.15,
    "alligator_crack": 0.20,
    "pothole": 0.20,
}


class UnsupportedOutputLayout(ValueError):
    pass


@dataclass(frozen=True)
class LetterboxMeta:
    width: int          # 原始图像宽（像素）
    height: int         # 原始图像高（像素）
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


def plan_tiles(width: int, height: int, tile: int, overlap: float = 0.2) -> list[tuple[int, int, int, int]]:
    """把大图切成带重叠的方形块；小图或未启用切片时返回整图一块。

    返回像素坐标 (x0, y0, x1, y1)。单块覆盖整图时下游走普通 letterbox，
    多块时每块恰好 tile×tile，等于把画面局部放大，利于高空小目标。
    """
    if width <= tile * 1.25 and height <= tile * 1.25:
        return [(0, 0, width, height)]
    step = max(1, int(tile * (1 - overlap)))

    def starts(length: int) -> list[int]:
        if length <= tile:
            return [0]
        values = list(range(0, length - tile + 1, step))
        if values[-1] + tile < length:
            last = length - tile
            # 末尾块与上一块过近（大量重叠）时替换上一块，避免重复推理
            if len(values) > 1 and last - values[-1] < step * 0.5:
                values[-1] = last
            else:
                values.append(last)
        return values

    return [(x, y, min(x + tile, width), min(y + tile, height))
            for y in starts(height) for x in starts(width)]


def decode_yolo_output(output: np.ndarray, meta: LetterboxMeta,
                       classes: list[str] = CLASSES, conf: float = 0.35,
                       iou: float = 0.45, conf_map: dict | None = None,
                       offset: tuple[int, int] = (0, 0)) -> list[dict]:
    """解码 YOLO 输出为像素坐标框；offset 为该块在原图中的左上角。"""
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

    thresholds = [float((conf_map or {}).get(name, conf)) for name in classes]
    ox, oy = offset
    candidates = []
    for row in preds:
        label = int(np.argmax(row[4:]))
        score = float(row[4 + label])
        if score < thresholds[label]:
            continue
        cx, cy, bw, bh = map(float, row[:4])
        x1 = max(0., min(float(meta.width), (cx - bw / 2 - meta.pad_x) / meta.scale))
        y1 = max(0., min(float(meta.height), (cy - bh / 2 - meta.pad_y) / meta.scale))
        x2 = max(0., min(float(meta.width), (cx + bw / 2 - meta.pad_x) / meta.scale))
        y2 = max(0., min(float(meta.height), (cy + bh / 2 - meta.pad_y) / meta.scale))
        if x2 - x1 < 2 or y2 - y1 < 2:
            continue
        candidates.append({"label": label, "cls": classes[label], "conf": score,
                           "xyxy": (x1 + ox, y1 + oy, x2 + ox, y2 + oy)})
    return nms(candidates, iou)


def nms(detections: list[dict], iou: float) -> list[dict]:
    """类别内 NMS（像素坐标），供块内与跨块合并共用。"""
    kept: list[dict] = []
    for det in sorted(detections, key=lambda d: d["conf"], reverse=True):
        x1, y1, x2, y2 = det["xyxy"]
        duplicate = False
        for old in kept:
            if old["cls"] != det["cls"]:
                continue
            ox1, oy1, ox2, oy2 = old["xyxy"]
            inter = max(0., min(x2, ox2) - max(x1, ox1)) * max(0., min(y2, oy2) - max(y1, oy1))
            union = (x2 - x1) * (y2 - y1) + (ox2 - ox1) * (oy2 - oy1) - inter
            if union > 0 and inter / union > iou:
                duplicate = True
                break
        if not duplicate:
            kept.append(det)
    return kept


def is_vegetation(frame: np.ndarray, xyxy, max_green: float = 0.30,
                  max_saturation: float = 0.30) -> bool:
    """判断框内是否为植被（草地/树木）区域，用于剔除俯拍画面里的彩色误检。

    沥青路面在 HSV 中接近灰色（饱和度低、几乎无绿色像素），
    植被呈高饱和绿色。实测病害框绿色占比为 0，草地误检为 0.45~0.68。
    """
    h, w = frame.shape[:2]
    x1, y1, x2, y2 = (int(round(v)) for v in xyxy)
    x1, y1 = max(0, x1), max(0, y1)
    x2, y2 = min(w, max(x1 + 1, x2)), min(h, max(y1 + 1, y2))
    if x2 <= x1 or y2 <= y1:
        return False
    roi = frame[y1:y2, x1:x2]
    hsv = cv2.cvtColor(roi, cv2.COLOR_BGR2HSV)
    hue, sat = hsv[..., 0], hsv[..., 1]
    green_ratio = float(((hue >= 35) & (hue <= 85) & (sat > 60)).mean())
    return green_ratio >= max_green or float(sat.mean()) >= max_saturation * 255


CRACK_CLASSES = ("longitudinal_crack", "transverse_crack")


def _clip_box(xyxy, width: int, height: int) -> tuple[int, int, int, int] | None:
    x1, y1, x2, y2 = (int(round(v)) for v in xyxy)
    x1, y1 = max(0, x1), max(0, y1)
    x2, y2 = min(width, max(x1 + 1, x2)), min(height, max(y1 + 1, y2))
    if x2 - x1 < 3 or y2 - y1 < 3:
        return None
    return x1, y1, x2, y2


def crack_orientation(frame: np.ndarray, xyxy, min_votes: int = 2) -> str | None:
    """用框内直线投票判断裂缝走向：纵向缝隙沿图像竖轴，横向缝隙沿横轴。

    HighRPD 的 line 标注不分纵横，模型容易把两者混淆。这里对检测框做
    Canny + HoughLinesP，仅当某一方向的票数占绝对优势（>=2 倍）时才改写，
    方向不明确时返回 None 表示保留模型原判。
    """
    height, width = frame.shape[:2]
    box = _clip_box(xyxy, width, height)
    if not box:
        return None
    x1, y1, x2, y2 = box
    crop = frame[y1:y2, x1:x2]
    gray = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY)
    gray = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8)).apply(gray)
    edges = cv2.Canny(gray, 50, 150)
    min_len = max(8, int(min(crop.shape[:2]) * 0.5))
    lines = cv2.HoughLinesP(edges, 1, np.pi / 180, threshold=12,
                            minLineLength=min_len, maxLineGap=6)
    if lines is None:
        return None
    vertical = horizontal = 0
    # OpenCV 4.x 返回 (N,1,4)，5.x 返回 (N,4)，统一成 (N,4) 后再遍历
    for line in np.asarray(lines).reshape(-1, 4):
        dx = abs(int(line[2]) - int(line[0]))
        dy = abs(int(line[3]) - int(line[1]))
        if max(dx, dy) < 4:
            continue
        if dy >= dx * 1.5:
            vertical += 1
        elif dx >= dy * 1.5:
            horizontal += 1
    if vertical + horizontal < min_votes:
        return None
    if vertical >= horizontal * 2:
        return "longitudinal_crack"
    if horizontal >= vertical * 2:
        return "transverse_crack"
    return None


def apply_crack_orientation(detections: list[dict], frame: np.ndarray,
                            enabled: bool = True) -> list[dict]:
    """按框内纹理方向纠正纵/横裂缝标签，其余类别原样保留。"""
    if not enabled:
        return detections
    for det in detections:
        if det["cls"] not in CRACK_CLASSES:
            continue
        decided = crack_orientation(frame, det["xyxy"])
        if decided and decided != det["cls"]:
            det["cls"] = decided
            det["label"] = CLASSES.index(decided)
    return detections


def _axis_of(xyxy) -> str:
    x1, y1, x2, y2 = xyxy
    return "v" if (y2 - y1) >= (x2 - x1) else "h"


def merge_collinear_cracks(detections: list[dict], max_gap: float = 12.0,
                           min_overlap: float = 0.5) -> list[dict]:
    """把同方向、首尾相接的裂缝框合并，避免长裂缝被切块边界切成多段。"""
    cracks = [d for d in detections if d["cls"] in CRACK_CLASSES]
    others = [d for d in detections if d["cls"] not in CRACK_CLASSES]
    if len(cracks) < 2:
        return detections

    merged = True
    while merged:
        merged = False
        for i in range(len(cracks)):
            if merged:
                break
            for j in range(i + 1, len(cracks)):
                a, b = cracks[i], cracks[j]
                if a["cls"] != b["cls"]:
                    continue
                axis = _axis_of(a["xyxy"])
                if _axis_of(b["xyxy"]) != axis:
                    continue
                ax1, ay1, ax2, ay2 = a["xyxy"]
                bx1, by1, bx2, by2 = b["xyxy"]
                if axis == "v":
                    gap = max(0.0, max(ay1, by1) - min(ay2, by2))
                    ov = min(ax2, bx2) - max(ax1, bx1)
                    base = min(ax2 - ax1, bx2 - bx1)
                else:
                    gap = max(0.0, max(ax1, bx1) - min(ax2, bx2))
                    ov = min(ay2, by2) - max(ay1, by1)
                    base = min(ay2 - ay1, by2 - by1)
                if base <= 0 or gap > max_gap or ov / base < min_overlap:
                    continue
                union = (min(ax1, bx1), min(ay1, by1), max(ax2, bx2), max(ay2, by2))
                keep, drop = (a, b) if a["conf"] >= b["conf"] else (b, a)
                keep["xyxy"] = union
                keep["conf"] = max(a["conf"], b["conf"])
                cracks.remove(drop)
                merged = True
                break
    return cracks + others
