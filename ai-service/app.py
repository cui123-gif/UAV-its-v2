# ============================================================
# UAV-ITS v2 AI 推理服务（真实推理，无任何模拟兜底）
#
# - 启动：uvicorn app:app --host 0.0.0.0 --port 8000
# - 权重：把训练导出的 ONNX 放到 ../weights/ 下，或用 MODEL_PATH 指定绝对路径
# - 类别：优先读取 ONNX 内的训练索引，兼容外部类别配置（CLASSES_JSON）
# - 切片：四类模型启用（纵向裂缝/横向裂缝/网裂/坑槽），大图自动切块放大并跨块 NMS
# - 后处理：植被过滤、裂缝走向纠偏与共线合并；可选外部模型清单补充推理
# - 无权重：/health 返回 model_loaded=false；/detect 返回 503，绝不伪造检测结果
# ============================================================
import hashlib
import json
import os
import re
import time
from pathlib import Path
from uuid import uuid4

import numpy as np
from fastapi import FastAPI, File, Form, HTTPException, Request, Response, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from inference import (
    CLASS_CATEGORIES,
    CLASSES as ROAD_CLASSES,
    DEFAULT_CLASS_CONF,
    DESIGN_CLASSES,
    UnsupportedOutputLayout,
    apply_crack_orientation,
    class_confidence_thresholds,
    decode_yolo_output,
    is_vegetation,
    letterbox,
    merge_collinear_cracks,
    model_classes,
    model_input_size,
    nms,
    plan_tiles,
    probe_model,
)
from ensemble import Ensemble
from external_models import load_optional_models, merge_detections

MODEL_PATH = os.environ.get(
    "MODEL_PATH",
    os.path.join(os.path.dirname(__file__), "..", "weights", "inspection_7cls.onnx"),
)
# The four-class high-altitude model alone was tuned with aggressive tiling
# and orientation heuristics. Preserve full-frame context for water and ice.
ROAD_DEFAULT = "1" if Path(MODEL_PATH).name == "road_damage_4cls_yolov8s_896.onnx" else "0"
INPUT_SIZE = int(os.environ.get("INPUT_SIZE", "512"))
CONF_THRESHOLD = float(os.environ.get("CONF_THRESHOLD", "0.30"))
IOU_THRESHOLD = float(os.environ.get("IOU_THRESHOLD", "0.45"))
# 切片推理：TILE_SCALE<1 时裁得比输入更小，等于把画面放大，利于高空小目标
TILE_ENABLED = os.environ.get("TILE_ENABLED", ROAD_DEFAULT) not in ("0", "false", "False")
TILE_SCALE = float(os.environ.get("TILE_SCALE", "0.75"))
TILE_OVERLAP = float(os.environ.get("TILE_OVERLAP", "0.2"))
# 植被过滤：俯拍画面里草地/树木容易被误判为病害，按框内绿色占比与饱和度剔除
VEG_FILTER_ENABLED = os.environ.get("VEG_FILTER", ROAD_DEFAULT) not in ("0", "false", "False")
VEG_MAX_GREEN = float(os.environ.get("VEG_MAX_GREEN", "0.30"))
VEG_MAX_SATURATION = float(os.environ.get("VEG_MAX_SATURATION", "0.30"))
# 裂缝后处理：HighRPD 不区分纵横，用框内纹路方向纠偏；长裂缝跨块断裂时按共线合并
CRACK_ORIENT_ENABLED = os.environ.get("CRACK_ORIENT", ROAD_DEFAULT) not in ("0", "false", "False")
CRACK_MERGE_ENABLED = os.environ.get("CRACK_MERGE", ROAD_DEFAULT) not in ("0", "false", "False")
CRACK_MERGE_GAP = float(os.environ.get("CRACK_MERGE_GAP", "12"))

# 与后端 app/core/constants.py 的 CATEGORIES 保持一致
MODEL_SOURCE = os.environ.get(
    "MODEL_SOURCE",
    "本地训练 YOLOv8s（RDD2020 + Pothole + HighRPD 航拍，4 类道路病害，896 输入）",
)
CLASSES = json.loads(os.environ["CLASSES_JSON"]) if os.environ.get("CLASSES_JSON") \
    else ROAD_CLASSES
CLASS_CONF = dict(DEFAULT_CLASS_CONF)
if os.environ.get("CLASS_CONF_JSON"):
    CLASS_CONF.update(json.loads(os.environ["CLASS_CONF_JSON"]))
CLASS_THRESHOLDS: dict[str, float] = {}

app = FastAPI(title="UAV-ITS AI 推理服务", version="2.0.0")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"],
                   allow_headers=["*"])

_session = None
_ensemble = None
_model_info: dict | None = None
_load_error: str | None = None


def _inference_session(ort, model_bytes: bytes, metadata):
    """Use CUDA when available, with bounded cuDNN workspace on 4 GB cards."""
    def open_session(providers):
        options = ort.SessionOptions()
        options.add_session_config_entry("session.intra_op.allow_spinning", "0")
        options.intra_op_num_threads = int(os.environ.get("ORT_THREADS", "4"))
        session = ort.InferenceSession(model_bytes, sess_options=options, providers=providers)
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
    global _session, _ensemble, _model_info, _load_error, INPUT_SIZE, CONF_THRESHOLD, CLASSES, CLASS_THRESHOLDS
    _session, _model_info, _ensemble = None, None, None
    path = os.path.abspath(MODEL_PATH)
    if not os.path.exists(path):
        _load_error = f"未找到权重文件：{path}"
        return
    try:
        metadata_path = os.path.splitext(path)[0] + ".metadata.json"
        metadata = json.loads(Path(metadata_path).read_text(encoding="utf-8")) if os.path.isfile(metadata_path) else {}
        if Path(path).name == "inspection_7cls.onnx" and not metadata.get("sha256"):
            raise ValueError("缺少七类模型校验信息")
        model_bytes = Path(path).read_bytes()
        sha256 = hashlib.sha256(model_bytes).hexdigest()
        if metadata.get("sha256") and metadata["sha256"] != sha256:
            raise ValueError("模型权重与同名元数据的校验值不一致")
        confidence = float(os.environ.get("CONF_THRESHOLD", metadata.get("conf_threshold", 0.30)))
        if not 0 <= confidence <= 1:
            raise ValueError("模型置信度阈值必须位于 0 到 1")
        import onnxruntime as ort
        sess, names, size, output_shape = _inference_session(ort, model_bytes, metadata)
        profile = os.getenv("DETECTION_PROFILE", "enhanced")
        use_ensemble = (profile in ("ensemble", "enhanced") and Path(path).name == "inspection_7cls.onnx"
                        and "INPUT_SIZE" not in os.environ and "CLASSES_JSON" not in os.environ)
        if use_ensemble:
            _ensemble = Ensemble(Path(path).with_suffix(f".{profile}.json"), sess, sha256, names,
                                 lambda data, spec: _inference_session(ort, data, spec))
        thresholds: dict[str, float] = {}
        if "CONF_THRESHOLD" not in os.environ:
            thresholds = {name: value for name, value in CLASS_CONF.items() if name in names}
            thresholds.update(class_confidence_thresholds(
                metadata.get("balanced_thresholds" if os.getenv("DETECTION_PROFILE") == "balanced"
                             and "balanced_thresholds" in metadata else "class_conf_thresholds", {}), names))
            if _ensemble:
                thresholds.update(_ensemble.thresholds)
            if os.environ.get("CLASS_CONF_JSON"):
                thresholds.update(class_confidence_thresholds(
                    json.loads(os.environ["CLASS_CONF_JSON"]), names))
        _model_info = {
            "path": path,
            "size_mb": round(len(model_bytes) / 1024 / 1024, 1),
            "input": sess.get_inputs()[0].name,
            "input_shape": list(sess.get_inputs()[0].shape),
            "output_shape": output_shape,
            "sha256": sha256,
            "source": metadata.get("source", MODEL_SOURCE),
            "license": metadata.get("license", "本地训练权重"),
            "provider": sess.get_providers()[0],
            "ensemble": ({"sha256": _ensemble.sha256, "sources": _ensemble.sources,
                          "sizes": _ensemble.views} if _ensemble else None),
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
    served_classes = list(dict.fromkeys(
        CLASSES + [name for model in _extra_models for name in model.classes])) if _session is not None else []
    return {
        "service": "uav-its-ai-service",
        "version": "2.0.0",
        "model_loaded": _session is not None,
        "model": _model_info,
        "model_source": _model_info.get("source", MODEL_SOURCE) if _model_info else MODEL_SOURCE,
        "model_license": _model_info.get("license", "本地训练权重") if _model_info else "本地训练权重",
        "output_layout": _model_info.get("output_shape") if _model_info else None,
        "load_error": _load_error,
        "classes": served_classes,
        "class_conf": CLASS_CONF,
        "missing_design_classes": sorted(DESIGN_CLASSES.difference(served_classes)),
        "extra_models": [model.to_dict() for model in _extra_models],
        "extra_model_errors": _extra_errors,
        "model_status": "degraded" if _extra_errors else ("ready" if _session is not None else "unavailable"),
        "input_size": INPUT_SIZE,
        "conf_threshold": CONF_THRESHOLD,
        "class_conf_thresholds": CLASS_THRESHOLDS if _session is not None else {},
        "iou_threshold": IOU_THRESHOLD,
        "tiling": {"enabled": TILE_ENABLED, "tile_scale": TILE_SCALE,
                   "overlap": TILE_OVERLAP},
        "veg_filter": {"enabled": VEG_FILTER_ENABLED, "max_green": VEG_MAX_GREEN,
                       "max_saturation": VEG_MAX_SATURATION},
        "crack_post": {"orient": CRACK_ORIENT_ENABLED, "merge": CRACK_MERGE_ENABLED,
                       "merge_gap": CRACK_MERGE_GAP},
        "time": time.strftime("%Y-%m-%d %H:%M:%S"),
    }


@app.get("/health/live")
def live():
    return {"ok": True}


@app.get("/health/ready")
def ready(response: Response):
    loaded = _session is not None
    if not loaded:
        response.status_code = 503
    return {"ok": loaded, "model_loaded": loaded}


@app.middleware("http")
async def log_inference_request(request: Request, call_next):
    if request.url.path not in {"/detect", "/detect-batch"}:
        return await call_next(request)
    request_id = request.headers.get("X-Request-ID", "")
    if not re.fullmatch(r"[a-f0-9]{32}", request_id):
        request_id = uuid4().hex
    started = time.perf_counter()
    status = 500
    try:
        response = await call_next(request)
        status = response.status_code
        response.headers["X-Request-ID"] = request_id
        return response
    finally:
        print(json.dumps({"event": "inference_request", "request_id": request_id,
                          "route": request.url.path, "status": status,
                          "duration_seconds": time.perf_counter() - started}), flush=True)


def _require_model():
    if _session is None:
        raise HTTPException(
            503,
            "模型未加载，无法执行检测。请训练并导出 ONNX 权重放到 weights/ 目录，"
            "或用 MODEL_PATH 指定权重路径后重启本服务。"
            + (f"（当前原因：{_load_error}）" if _load_error else ""),
        )


SUSPECT_RATIO = 0.5          # 疑似阈值 = 主阈值 × 0.5
SUSPECT_MAX_PER_CLASS = 2    # 每类最多保留的疑似框
SUSPECT_MAX_TOTAL = 6        # 疑似框总数上限


def _main_threshold(cls_name: str, conf: float | None) -> float:
    if conf is None:
        return float(CLASS_THRESHOLDS.get(cls_name, CONF_THRESHOLD))
    return float(conf)


def _decode(output, meta, conf, iou, offset=(0, 0), suspect=False):
    if conf is not None:
        threshold = float(conf) * (SUSPECT_RATIO if suspect else 1.0)
        rows = decode_yolo_output(output, meta, CLASSES, threshold, iou, offset=offset)
    elif suspect:
        low = {k: max(0.01, v * SUSPECT_RATIO) for k, v in CLASS_THRESHOLDS.items()}
        rows = decode_yolo_output(output, meta, CLASSES, CONF_THRESHOLD * SUSPECT_RATIO, iou,
                                  low, offset=offset)
    else:
        rows = decode_yolo_output(output, meta, CLASSES, CONF_THRESHOLD, iou,
                                  CLASS_THRESHOLDS, offset=offset)
    sha = (_model_info or {}).get("sha256")
    if sha:
        for row in rows:
            row["model_sha256"] = sha
    return rows


def _tiles_for(frame):
    height, width = frame.shape[:2]
    if TILE_ENABLED:
        tile_px = max(64, int(round(INPUT_SIZE * TILE_SCALE)))
        return plan_tiles(width, height, tile_px, TILE_OVERLAP)
    return [(0, 0, width, height)]

def _run_model(tensors: list[np.ndarray], dynamic: bool) -> list[np.ndarray]:
    if dynamic and len(tensors) > 1:
        batch = np.concatenate(tensors, axis=0)
        outputs = _session.run(None, {_model_info["input"]: batch})[0]  # type: ignore[index]
        return [outputs[index] for index in range(len(tensors))]
    return [_session.run(None, {_model_info["input"]: tensor})[0] for tensor in tensors]  # type: ignore[index]


def _infer_tiles(frames, offset, iou, conf, suspect=False):
    if _ensemble and _model_info.get("ensemble"):
        predictions = _ensemble.predict(frames, iou, offset, conf)
        factor = SUSPECT_RATIO if suspect else 1.0
        def threshold(row):
            main = _main_threshold(row["cls"], conf)
            # Mean foreground probability differs from YOLO confidence. Avoid passing
            # every connected component to reviewers when using the default mask cut.
            if suspect and conf is None and row.get("model_id") in _ensemble.segmenters:
                return min(main, max(factor * main, .65))
            return factor * main
        return [[row for row in rows if row["conf"] >= threshold(row)]
                for rows in predictions]
    prepared = [letterbox(frame, INPUT_SIZE) for frame in frames]
    outputs = _run_model([item[0] for item in prepared], _model_info["input_shape"][0] != 1)
    return [_decode(output, meta, conf, iou, offset=offset, suspect=suspect)
            for output, (_, meta) in zip(outputs, prepared)]


def _postprocess(frame, raw: list[dict], iou: float, conf: float | None = None,
                 include_suspect: bool = True) -> list[dict]:
    """跨块 NMS、植被过滤、裂缝纠偏/合并，输出规范化检测字典。"""
    height, width = frame.shape[:2]
    total_area = float(width * height)
    main_raw = [d for d in raw if d["conf"] >= _main_threshold(d["cls"], conf)]
    suspect_raw = [d for d in raw if d["conf"] < _main_threshold(d["cls"], conf)] if include_suspect else []
    kept = nms(main_raw, iou)
    if VEG_FILTER_ENABLED:
        kept = [d for d in kept
                if not is_vegetation(frame, d["xyxy"], VEG_MAX_GREEN, VEG_MAX_SATURATION)]
    kept = apply_crack_orientation(kept, frame, CRACK_ORIENT_ENABLED)
    if CRACK_MERGE_ENABLED:
        kept = merge_collinear_cracks(kept, max_gap=CRACK_MERGE_GAP)
    def pack(d: dict, suspect: bool) -> dict:
        x1, y1, x2, y2 = d["xyxy"]
        bw, bh = x2 - x1, y2 - y1
        row = {
            "cls": d["cls"],
            "category": CLASS_CATEGORIES.get(d["cls"], "B"),
            "conf": round(d["conf"], 4),
            "bbox": [round(x1 / width, 4), round(y1 / height, 4),
                     round(bw / width, 4), round(bh / height, 4)],
            "area": round(bw * bh / total_area, 4),
            "width_px": round(bw, 1),
            "height_px": round(bh, 1),
            "area_ratio": round(bw * bh / total_area, 4),
        }
        if d.get("model_id"):
            row["model_id"] = d["model_id"]
        if d.get("model_sha256"):
            row["model_sha256"] = d["model_sha256"]
        if suspect:
            row["suspect"] = True
        return row

    detections = [pack(d, False) for d in kept]

    if suspect_raw:
        per_cls: dict[str, int] = {}
        picked: list[dict] = []
        for d in sorted(nms(suspect_raw, iou), key=lambda x: x["conf"], reverse=True):
            n = per_cls.get(d["cls"], 0)
            if n >= SUSPECT_MAX_PER_CLASS:
                continue
            per_cls[d["cls"]] = n + 1
            picked.append(pack(d, True))
            if len(picked) >= SUSPECT_MAX_TOTAL:
                break
        detections.extend(picked)

    detections.sort(key=lambda item: (bool(item.get("suspect")), -item["conf"]))
    return detections


@app.post("/detect")
async def detect(file: UploadFile = File(...), conf: float | None = Form(None, ge=0, le=1),
                 iou: float = Form(IOU_THRESHOLD, ge=0, le=1),
                 include_suspect: bool = Form(True)):
    """单张影像推理，返回归一化 bbox（0~1）、像素尺寸与统一类别字典中的类别名。

    大图会按 TILE_SCALE 切块放大推理，跨块结果按类别做 NMS 合并。
    conf 显式传入时对所有类别生效；未传时使用分类别阈值（模型元数据 / CLASS_CONF）。
    低于主阈值的候选按疑似阈值回收。默认分割模型使用 0.65 下限，其他候选使用主阈值的 SUSPECT_RATIO 倍。
    """
    _require_model()
    import cv2

    data = await file.read()
    frame = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)
    if frame is None:
        raise HTTPException(400, "图片解码失败，请确认文件为有效 JPEG/TIFF 影像")

    t0 = time.time()
    height, width = frame.shape[:2]
    tiles = _tiles_for(frame)
    raw: list[dict] = []
    try:
        for x0, y0, x1, y1 in tiles:
            raw.extend(_infer_tiles([frame[y0:y1, x0:x1]], (x0, y0), iou, conf, include_suspect)[0])
        detections = _postprocess(frame, raw, iou, conf, include_suspect)
        for model in _extra_models:
            detections.extend(model.detect_frames([frame], conf, iou)[0])
        if _extra_models:
            detections = merge_detections(detections, iou)
    except (UnsupportedOutputLayout, RuntimeError, ValueError) as exc:
        raise HTTPException(503, str(exc)) from exc
    detections.sort(key=lambda item: (bool(item.get("suspect")), -item["conf"]))
    return {"width": width, "height": height, "tile_count": len(tiles),
            "elapsed_ms": round((time.time() - t0) * 1000, 1), "detections": detections}


@app.post("/detect-batch")
async def detect_batch(files: list[UploadFile] = File(...),
                       conf: float | None = Form(None, ge=0, le=1),
                       iou: float = Form(IOU_THRESHOLD, ge=0, le=1)):
    """Detect up to eight video frames in one request, batching dynamic ONNX models.

    Uses the same tiling and post-processing as /detect so image and video results agree.
    """
    _require_model()
    import cv2

    if not 1 <= len(files) <= 8:
        raise HTTPException(400, "每批须包含 1 至 8 帧")
    frames = []
    for file in files:
        frame = cv2.imdecode(np.frombuffer(await file.read(), np.uint8), cv2.IMREAD_COLOR)
        if frame is None:
            raise HTTPException(400, "视频帧解码失败")
        frames.append(frame)
    t0 = time.time()
    layouts = [_tiles_for(frame) for frame in frames]
    raw_per_frame: list[list[dict]] = [[] for _ in frames]
    try:
        if all(layout == layouts[0] for layout in layouts):
            for x0, y0, x1, y1 in layouts[0]:
                crops = [frame[y0:y1, x0:x1] for frame in frames]
                for dest, rows in zip(raw_per_frame, _infer_tiles(crops, (x0, y0), iou, conf)):
                    dest.extend(rows)
        else:
            for index, frame in enumerate(frames):
                for x0, y0, x1, y1 in layouts[index]:
                    raw_per_frame[index].extend(
                        _infer_tiles([frame[y0:y1, x0:x1]], (x0, y0), iou, conf)[0])
        results = [_postprocess(frame, raw, iou) for frame, raw in zip(frames, raw_per_frame)]
        for model in _extra_models:
            additions = model.detect_frames(frames, conf, iou)
            for rows, extra in zip(results, additions):
                rows.extend(extra)
        if _extra_models:
            results = [merge_detections(rows, iou) for rows in results]
        for rows in results:
            rows.sort(key=lambda item: item["conf"], reverse=True)
    except (UnsupportedOutputLayout, RuntimeError, ValueError) as exc:
        raise HTTPException(503, str(exc)) from exc
    return {"elapsed_ms": round((time.time() - t0) * 1000, 1), "results": results}


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=int(os.environ.get("PORT", 8000)))
