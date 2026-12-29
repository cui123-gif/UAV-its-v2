"""Optional, digest-pinned ONNX detectors that supplement the primary model."""
from ast import literal_eval
from dataclasses import dataclass
import hashlib
import json
from pathlib import Path

import numpy as np

from inference import (
    class_confidence_thresholds, decode_yolo_output, letterbox, model_input_size,
    probe_model, validate_classes,
)


def _embedded_names(metadata: dict) -> list[str] | None:
    raw = metadata.get("names")
    if not raw:
        return None
    names = literal_eval(raw)
    if isinstance(names, dict):
        if set(names) != set(range(len(names))):
            raise ValueError("ONNX 类别编号必须从 0 连续排列")
        names = [names[index] for index in range(len(names))]
    if not isinstance(names, list) or not names or any(not isinstance(name, str) for name in names):
        raise ValueError("ONNX 类别元数据无效")
    return names


def _overlap(a: list[float], b: list[float]) -> float:
    ax1, ay1, aw, ah = a
    bx1, by1, bw, bh = b
    intersect = max(0, min(ax1 + aw, bx1 + bw) - max(ax1, bx1)) * max(
        0, min(ay1 + ah, by1 + bh) - max(ay1, by1))
    union = aw * ah + bw * bh - intersect
    return intersect / union if union else 0.0


def merge_detections(rows: list[dict], iou: float) -> list[dict]:
    """Suppress overlapping predictions of the same business class across models."""
    kept = []
    for row in sorted(rows, key=lambda item: item["conf"], reverse=True):
        if not any(old["cls"] == row["cls"] and _overlap(old["bbox"], row["bbox"]) > iou
                   for old in kept):
            kept.append(row)
    return kept


@dataclass
class ExternalModel:
    id: str
    path: Path
    sha256: str
    source: str
    license: str
    session: object
    input_name: str
    input_shape: list
    input_size: int
    classes: list[str]
    conf_threshold: float
    class_conf_thresholds: dict[str, float]

    def to_dict(self) -> dict:
        return {"id": self.id, "path": str(self.path), "sha256": self.sha256,
                "source": self.source, "license": self.license, "classes": self.classes,
                "input_size": self.input_size, "provider": self.session.get_providers()[0]}

    def detect_frames(self, frames: list[np.ndarray], conf: float | None = None,
                      iou: float = 0.45) -> list[list[dict]]:
        prepared = [letterbox(frame, self.input_size) for frame in frames]
        if self.input_shape[0] != 1:
            batch = np.concatenate([item[0] for item in prepared], axis=0)
            output = self.session.run(None, {self.input_name: batch})[0]
            predictions = [output[index] for index in range(len(frames))]
        else:
            predictions = [self.session.run(None, {self.input_name: item[0]})[0]
                           for item in prepared]
        results = [decode_yolo_output(prediction, meta, self.classes,
                                      self.conf_threshold if conf is None else conf, iou,
                                      self.class_conf_thresholds if conf is None else None)
                   for prediction, (_, meta) in zip(predictions, prepared)]
        for rows in results:
            for row in rows:
                row["model_id"] = self.id
                row["model_sha256"] = self.sha256
        return results


def _load_one(entry: dict, manifest: Path, ort) -> ExternalModel:
    model_id = entry["id"]
    if not isinstance(model_id, str) or not model_id or len(model_id) > 80 or "/" in model_id or "\\" in model_id:
        raise ValueError("外部模型 id 无效")
    relative_path = Path(entry["path"])
    if relative_path.is_absolute() or ".." in relative_path.parts:
        raise ValueError("外部模型路径必须位于清单目录内")
    path = (manifest.parent / relative_path).resolve()
    if not path.is_relative_to(manifest.parent.resolve()):
        raise ValueError("外部模型路径必须位于清单目录内")
    supplied = entry["sha256"]
    if not isinstance(supplied, str) or len(supplied) != 64:
        raise ValueError("必须提供 64 位 SHA-256")
    expected = supplied.lower()
    model_bytes = path.read_bytes()
    actual = hashlib.sha256(model_bytes).hexdigest()
    if actual != expected:
        raise ValueError("外部模型 SHA-256 与清单不一致")
    source_names = entry["classes"]
    if not isinstance(source_names, list) or not source_names or len(source_names) != len(set(source_names)):
        raise ValueError("外部模型源类别顺序无效")
    mapping = entry["class_map"]
    if not isinstance(mapping, dict) or set(mapping) != set(source_names):
        raise ValueError("每个源类别必须明确映射到一个业务类别")
    targets = validate_classes([mapping[name] for name in source_names])
    for field in ("source", "license"):
        if not isinstance(entry.get(field), str) or not entry[field].strip():
            raise ValueError(f"外部模型缺少 {field}")
    session = ort.InferenceSession(model_bytes, providers=["CPUExecutionProvider"])
    embedded = session.get_modelmeta().custom_metadata_map
    names = _embedded_names(embedded)
    if names is not None and names != source_names:
        raise ValueError("清单类别顺序与 ONNX 元数据不一致")
    input_info = session.get_inputs()[0]
    size = model_input_size(input_info.shape, embedded, entry.get("input_size"))
    probe_model(session, targets, size)
    confidence = float(entry.get("conf_threshold", 0.25))
    if not 0 <= confidence <= 1:
        raise ValueError("外部模型置信度阈值必须位于 0 到 1")
    thresholds = class_confidence_thresholds(entry.get("class_conf_thresholds", {}), targets)
    return ExternalModel(model_id, path, actual, entry["source"], entry["license"], session,
                         input_info.name, list(input_info.shape), size, targets,
                         confidence, thresholds)


def load_optional_models(manifest: Path | None) -> tuple[list[ExternalModel], dict[str, str]]:
    if manifest is None:
        return [], {}
    try:
        data = json.loads(manifest.read_text(encoding="utf-8"))
        entries = data["models"]
        if not isinstance(entries, list):
            raise ValueError("models 必须是数组")
    except (OSError, ValueError, KeyError, TypeError) as exc:
        return [], {"manifest": str(exc)[:300]}
    import onnxruntime as ort

    models: list[ExternalModel] = []
    errors: dict[str, str] = {}
    seen = set()
    for index, entry in enumerate(entries):
        if not isinstance(entry, dict):
            errors[str(index)] = "模型配置必须是对象"
            continue
        if entry.get("enabled") is not True:
            continue
        model_id = str(entry.get("id", index))
        if model_id in seen:
            errors[model_id] = "外部模型 id 重复"
            continue
        seen.add(model_id)
        try:
            models.append(_load_one(entry, manifest, ort))
        except (OSError, ValueError, KeyError, TypeError, RuntimeError, IndexError) as exc:
            errors[model_id] = str(exc)[:300]
    return models, errors
