# ============================================================
# UAV-ITS v2 AI 推理服务（真实推理，无任何模拟兜底）
#
# - 启动：uvicorn app:app --host 0.0.0.0 --port 8000
# - 权重：把训练导出的 ONNX 放到 ../weights/ 下，或用 MODEL_PATH 指定绝对路径
# - 类别：优先读取 ONNX 内的训练索引，兼容外部类别配置
# - 无权重：/health 返回 model_loaded=false；/detect 返回 503，绝不伪造检测结果
# ============================================================
import hashlib
import json
import os
import time
from pathlib import Path

import numpy as np
from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from inference import (
    CLASSES as ROAD_CLASSES, DESIGN_CLASSES, UnsupportedOutputLayout, class_confidence_thresholds,
    decode_yolo_output, letterbox, model_classes, model_input_size, probe_model,
)
from external_models import load_optional_models, merge_detections

MODEL_PATH = os.environ.get(
    "MODEL_PATH", os.path.join(os.path.dirname(__file__), "..", "weights", "uav_its.onnx")
)
INPUT_SIZE = int(os.environ.get("INPUT_SIZE", "640"))
CONF_THRESHOLD = float(os.environ.get("CONF_THRESHOLD", "0.35"))
IOU_THRESHOLD = float(os.environ.get("IOU_THRESHOLD", "0.45"))

CLASSES = ROAD_CLASSES
CLASS_THRESHOLDS: dict[str, float] = {}

app = FastAPI(title="UAV-ITS AI 推理服务", version="2.0.0")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"],
                   allow_headers=["*"])

_session = None
_model_info: dict | None = None
_load_error: str | None = None


def _inference_session(ort, model_bytes: bytes, metadata):
    """Use CUDA when available, with bounded cuDNN workspace on 4 GB cards."""
    def open_session(providers):
        session = ort.InferenceSession(model_bytes, providers=providers)
        embedded = session.get_modelmeta().custom_metadata_map
        declared = json.loads(os.environ["CLASSES_JSON"]) if "CLASSES_JSON" in os.environ else metadata.get("classes")
        names = model_classes(embedded, declared)
        configured_size = int(os.environ["INPUT_SIZE"]) if "INPUT_SIZE" in os.environ else metadata.get("input_size")
        shape = session.get_inputs()[0].shape
        size = model_input_size(shape, embedded, configured_size)
        return session, names, size, probe_model(session, names, size)

    preference = os.environ.get("AI_DEVICE", "auto").lower()
    if preference not in {"auto", "cpu", "cuda"}:
        raise ValueError("AI_DEVICE must be auto, cpu or cuda")
    if preference != "cpu" and "CUDAExecutionProvider" in ort.get_available_providers():
        try:
            # PyTorch's CUDA installation can supply the matching DLLs on Windows.
            try:
                import torch  # noqa: F401
            except ImportError:
                pass
            options = {"cudnn_conv_algo_search": "DEFAULT", "gpu_mem_limit": str(1500 * 1024 * 1024)}
            result = open_session([
                ("CUDAExecutionProvider", options), "CPUExecutionProvider"])
            session = result[0]
            if "CUDAExecutionProvider" not in session.get_providers():
                raise RuntimeError("CUDA provider did not initialize")
            return result
        except Exception:
            if preference == "cuda":
                raise
    elif preference == "cuda":
        raise RuntimeError("CUDAExecutionProvider is unavailable")
    return open_session(["CPUExecutionProvider"])


def load_model() -> None:
    """启动时预加载模型；失败只记录原因，服务照常启动，/detect 返回 503。"""
    global _session, _model_info, _load_error, INPUT_SIZE, CONF_THRESHOLD, CLASSES, CLASS_THRESHOLDS
    _session, _model_info = None, None
    path = os.path.abspath(MODEL_PATH)
    if not os.path.exists(path):
        _load_error = f"未找到权重文件：{path}"
        return
    try:
        metadata_path = os.path.splitext(path)[0] + ".metadata.json"
        metadata = json.loads(Path(metadata_path).read_text(encoding="utf-8")) if os.path.isfile(metadata_path) else {}
        model_bytes = Path(path).read_bytes()
        sha256 = hashlib.sha256(model_bytes).hexdigest()
        if metadata.get("sha256") and metadata["sha256"] != sha256:
            raise ValueError("模型权重与同名元数据的校验值不一致")
        confidence = float(os.environ.get("CONF_THRESHOLD", metadata.get("conf_threshold", 0.35)))
        if not 0 <= confidence <= 1:
            raise ValueError("模型置信度阈值必须位于 0 到 1")
        import onnxruntime as ort
        sess, names, size, output_shape = _inference_session(ort, model_bytes, metadata)
        thresholds = {} if "CONF_THRESHOLD" in os.environ else class_confidence_thresholds(
            metadata.get("class_conf_thresholds", {}), names)
        _model_info = {
            "path": path,
            "size_mb": round(len(model_bytes) / 1024 / 1024, 1),
            "input": sess.get_inputs()[0].name,
            "input_shape": list(sess.get_inputs()[0].shape),
            "output_shape": output_shape,
            "sha256": sha256,
            "source": metadata.get("source", "VivekVagale/road-hazard YOLO11n RDD2022 India"),
            "license": metadata.get("license", "MIT"),
            "provider": sess.get_providers()[0],
        }
        CLASSES, INPUT_SIZE, CONF_THRESHOLD = names, size, confidence
        CLASS_THRESHOLDS = thresholds
        _session = sess
        _load_error = None
    except Exception as e:  # 依赖缺失 / 权重损坏
        _load_error = str(e)[:300]


load_model()
_default_extra_manifest = Path(MODEL_PATH).resolve().parent / "external-models.json"
_extra_manifest = Path(os.environ["EXTRA_MODELS_MANIFEST"]) if os.environ.get("EXTRA_MODELS_MANIFEST") else (
    _default_extra_manifest if _default_extra_manifest.is_file() else None)
_extra_models, _extra_errors = load_optional_models(_extra_manifest)


@app.get("/health")
def health():
    served_classes = list(dict.fromkeys(CLASSES + [name for model in _extra_models for name in model.classes])) if _session is not None else []
    return {
        "service": "uav-its-ai-service",
        "version": "2.0.0",
        "model_loaded": _session is not None,
        "model": _model_info,
        "model_source": _model_info["source"] if _model_info else None,
        "model_license": _model_info["license"] if _model_info else None,
        "output_layout": _model_info.get("output_shape") if _model_info else None,
        "load_error": _load_error,
        "classes": served_classes,
        "missing_design_classes": sorted(DESIGN_CLASSES.difference(served_classes)),
        "extra_models": [model.to_dict() for model in _extra_models],
        "extra_model_errors": _extra_errors,
        "model_status": "degraded" if _extra_errors else ("ready" if _session is not None else "unavailable"),
        "input_size": INPUT_SIZE,
        "conf_threshold": CONF_THRESHOLD,
        "class_conf_thresholds": CLASS_THRESHOLDS if _session is not None else {},
        "iou_threshold": IOU_THRESHOLD,
        "time": time.strftime("%Y-%m-%d %H:%M:%S"),
    }


def _require_model():
    if _session is None:
        raise HTTPException(
            503,
            "模型未加载，无法执行检测。请训练并导出 ONNX 权重放到 weights/ 目录，"
            "或用 MODEL_PATH 指定权重路径后重启本服务。"
            + (f"（当前原因：{_load_error}）" if _load_error else ""),
        )


@app.post("/detect")
async def detect(file: UploadFile = File(...), conf: float | None = Form(None, ge=0, le=1),
                 iou: float = Form(IOU_THRESHOLD, ge=0, le=1)):
    """单张影像推理，返回归一化 bbox（0~1）与统一类别字典中的类别名。"""
    _require_model()
    import cv2

    data = await file.read()
    frame = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)
    if frame is None:
        raise HTTPException(400, "图片解码失败，请确认文件为有效 JPEG/TIFF 影像")

    t0 = time.time()
    inp, meta = letterbox(frame, INPUT_SIZE)
    outputs = _session.run(None, {_model_info["input"]: inp})  # type: ignore[index]
    try:
        dets = _decode(outputs[0], meta, conf, iou)
        for model in _extra_models:
            dets.extend(model.detect_frames([frame], conf, iou)[0])
        if _extra_models:
            dets = merge_detections(dets, iou)
    except (UnsupportedOutputLayout, RuntimeError, ValueError) as exc:
        raise HTTPException(503, str(exc)) from exc
    elapsed = round((time.time() - t0) * 1000, 1)
    return {"width": meta.width, "height": meta.height, "elapsed_ms": elapsed, "detections": dets}


@app.post("/detect-batch")
async def detect_batch(files: list[UploadFile] = File(...),
                       conf: float | None = Form(None, ge=0, le=1), iou: float = Form(IOU_THRESHOLD, ge=0, le=1)):
    """Detect up to eight video frames in one request, batching dynamic ONNX models."""
    _require_model()
    import cv2

    if not 1 <= len(files) <= 8:
        raise HTTPException(400, "每批须包含 1 至 8 帧")
    prepared = []
    frames = []
    for file in files:
        frame = cv2.imdecode(np.frombuffer(await file.read(), np.uint8), cv2.IMREAD_COLOR)
        if frame is None:
            raise HTTPException(400, "视频帧解码失败")
        frames.append(frame)
        prepared.append(letterbox(frame, INPUT_SIZE))
    t0 = time.time()
    dynamic = _model_info["input_shape"][0] != 1
    if dynamic:
        batch = np.concatenate([item[0] for item in prepared], axis=0)
        outputs = _session.run(None, {_model_info["input"]: batch})[0]
        predictions = [outputs[index] for index in range(len(prepared))]
    else:
        predictions = [_session.run(None, {_model_info["input"]: item[0]})[0]
                       for item in prepared]
    try:
        results = [_decode(pred, item[1], conf, iou) for pred, item in zip(predictions, prepared)]
        for model in _extra_models:
            additions = model.detect_frames(frames, conf, iou)
            for rows, extra in zip(results, additions):
                rows.extend(extra)
        if _extra_models:
            results = [merge_detections(rows, iou) for rows in results]
    except (UnsupportedOutputLayout, RuntimeError, ValueError) as exc:
        raise HTTPException(503, str(exc)) from exc
    return {"elapsed_ms": round((time.time() - t0) * 1000, 1), "results": results}


def _decode(output, meta, conf, iou):
    if conf is not None:
        rows = decode_yolo_output(output, meta, CLASSES, conf, iou)
    else:
        rows = decode_yolo_output(output, meta, CLASSES, CONF_THRESHOLD, iou, CLASS_THRESHOLDS)
    for row in rows:
        row["model_sha256"] = _model_info["sha256"]
    return rows


def _nms(boxes, scores, iou_thr):
    """标准 NMS，返回保留索引。"""
    if not boxes:
        return []
    b = np.array(boxes, dtype=np.float32)
    s = np.array(scores, dtype=np.float32)
    x1, y1 = b[:, 0], b[:, 1]
    x2, y2 = b[:, 0] + b[:, 2], b[:, 1] + b[:, 3]
    areas = (x2 - x1) * (y2 - y1)
    order = s.argsort()[::-1]
    keep = []
    while order.size > 0:
        i = int(order[0])
        keep.append(i)
        rest = order[1:]
        if rest.size == 0:
            break
        xx1 = np.maximum(x1[i], x1[rest])
        yy1 = np.maximum(y1[i], y1[rest])
        xx2 = np.minimum(x2[i], x2[rest])
        yy2 = np.minimum(y2[i], y2[rest])
        inter = np.maximum(0, xx2 - xx1) * np.maximum(0, yy2 - yy1)
        ovr = inter / (areas[i] + areas[rest] - inter + 1e-6)
        order = rest[np.where(ovr <= iou_thr)[0]]
    return keep


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=int(os.environ.get("PORT", 8000)))
