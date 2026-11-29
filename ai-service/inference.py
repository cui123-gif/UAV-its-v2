"""YOLO11 road-damage preprocessing and postprocessing."""
from ast import literal_eval
from dataclasses import dataclass

import cv2
import numpy as np

CLASSES = ["longitudinal_crack", "transverse_crack", "alligator_crack", "pothole"]

CLASS_CATEGORIES = {
    "rock": "A", "fallen_tree": "A", "deposit": "A", "other_obstacle": "A",
    "water": "B", "ice_snow": "B", "surface_damage": "B",
    **dict.fromkeys(CLASSES, "B"),
    "road_ice": "B", "road_snow": "B",
    "slope_disease": "C", "tunnel_disease": "C", "slope_collapse": "C",
    "unstable_rock": "C", "protective_net_damage": "C", "retaining_wall_damage": "C",
    "tunnel_lining_crack": "C", "tunnel_portal_disease": "C",
}

DESIGN_CLASSES = frozenset({
    "rock", "fallen_tree", "deposit", "other_obstacle", "water", "road_ice",
    "road_snow", *CLASSES, "slope_collapse", "unstable_rock", "protective_net_damage",
    "retaining_wall_damage", "tunnel_lining_crack", "tunnel_portal_disease",
})


class UnsupportedOutputLayout(ValueError):
    pass


def validate_classes(names: list | dict) -> list[str]:
    """Use numeric label order, preserving the meaning of each output channel."""
    if isinstance(names, dict):
        if set(names) != set(range(len(names))):
            raise ValueError("模型类别编号必须从 0 连续排列")
        names = [names[index] for index in range(len(names))]
    if not isinstance(names, list) or not names:
        raise ValueError("模型类别列表不能为空")
    if any(not isinstance(name, str) or name not in CLASS_CATEGORIES for name in names):
        raise ValueError(f"模型包含未知病害类别：{names}")
    if len(names) != len(set(names)):
        raise ValueError("模型病害类别不可重复")
    return names


def onnx_classes(metadata: dict) -> list[str] | None:
    raw = metadata.get("names")
    return validate_classes(literal_eval(raw)) if raw else None


def model_classes(embedded: dict, declared: list | dict | None = None) -> list[str]:
    names = onnx_classes(embedded)
    if declared is None:
        return names or CLASSES
    declared = validate_classes(declared)
    if names is not None and declared != names:
        raise ValueError("配置类别与 ONNX 输出类别顺序不一致")
    return declared


def class_confidence_thresholds(raw: dict, names: list[str]) -> dict[str, float]:
    if not isinstance(raw, dict) or raw.keys() - set(names):
        raise ValueError("类别阈值必须使用当前模型的类别")
    thresholds = {name: float(value) for name, value in raw.items()}
    if any(not 0 <= value <= 1 for value in thresholds.values()):
        raise ValueError("类别阈值必须位于 0 到 1")
    return thresholds


def model_input_size(shape: list, embedded: dict, configured: int | None = None) -> int:
    if len(shape) != 4 or shape[1] != 3 or (isinstance(shape[0], int) and shape[0] != 1):
        raise ValueError(f"不支持的模型输入形状：{shape}")
    export_size = literal_eval(embedded["imgsz"]) if "imgsz" in embedded else None
    size = configured or (export_size[0] if export_size else shape[2])
    if not isinstance(size, int) or size <= 0:
        raise ValueError("请为 ONNX 模型配置有效的正方形输入尺寸")
    if any(isinstance(axis, int) and axis != size for axis in shape[2:]):
        raise ValueError(f"配置输入尺寸与 ONNX 输入形状不一致：{size} vs {shape}")
    return size


def probe_model(session, names: list[str], size: int) -> list[int]:
    input_name = session.get_inputs()[0].name
    output = session.run(None, {input_name: np.zeros((1, 3, size, size), dtype=np.float32)})[0]
    if output.ndim != 3 or output.shape[0] != 1:
        raise UnsupportedOutputLayout(f"不支持的模型输出形状：{output.shape}")
    decode_yolo_output(output, LetterboxMeta(size, size, size, 1.0, 0, 0), names, conf=1.0)
    return list(output.shape)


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
    resized_w, resized_h = max(1, round(width * scale)), max(1, round(height * scale))
    pad_x, pad_y = (size - resized_w) // 2, (size - resized_h) // 2
    canvas = np.full((size, size, 3), 114, dtype=np.uint8)
    canvas[pad_y:pad_y + resized_h, pad_x:pad_x + resized_w] = cv2.resize(
        frame, (resized_w, resized_h), interpolation=cv2.INTER_LINEAR)
    tensor = cv2.cvtColor(canvas, cv2.COLOR_BGR2RGB).transpose(2, 0, 1)
    return np.ascontiguousarray(tensor[None], dtype=np.float32) / 255, LetterboxMeta(
        width, height, size, scale, pad_x, pad_y)


def decode_yolo_output(output: np.ndarray, meta: LetterboxMeta,
                       classes: list[str] = CLASSES, conf: float = 0.35,
                       iou: float = 0.45, thresholds: dict[str, float] | None = None) -> list[dict]:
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
    labels = np.argmax(preds[:, 4:], axis=1)
    scores = preds[np.arange(len(preds)), 4 + labels]
    confidence = conf
    if thresholds:
        limits = [thresholds.get(cls, conf) for cls in classes]
        confidence = np.asarray(limits, dtype=scores.dtype)[labels]
    selected = scores >= confidence
    boxes = preds[selected, :4]
    labels, scores = labels[selected], scores[selected]
    if len(boxes):
        x1 = np.clip((boxes[:, 0] - boxes[:, 2] / 2 - meta.pad_x) / meta.scale, 0, meta.width)
        y1 = np.clip((boxes[:, 1] - boxes[:, 3] / 2 - meta.pad_y) / meta.scale, 0, meta.height)
        x2 = np.clip((boxes[:, 0] + boxes[:, 2] / 2 - meta.pad_x) / meta.scale, 0, meta.width)
        y2 = np.clip((boxes[:, 1] + boxes[:, 3] / 2 - meta.pad_y) / meta.scale, 0, meta.height)
        valid = (x2 > x1) & (y2 > y1)
        candidates = list(zip(labels[valid].astype(int), scores[valid].astype(float),
                              x1[valid].astype(float), y1[valid].astype(float),
                              x2[valid].astype(float), y2[valid].astype(float)))
    else:
        candidates = []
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
    return [{"cls": classes[label], "category": CLASS_CATEGORIES.get(classes[label]), "conf": round(score, 4),
             "bbox": [round(x1/meta.width, 4), round(y1/meta.height, 4),
                      round((x2-x1)/meta.width, 4), round((y2-y1)/meta.height, 4)],
             "area": round((x2-x1)*(y2-y1)/(meta.width*meta.height), 4)}
            for label, score, x1, y1, x2, y2 in kept]
