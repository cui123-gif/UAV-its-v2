# ============================================================
# UAV-ITS v2 AI 推理服务（真实推理，无任何模拟兜底）
#
# - 启动：uvicorn app:app --host 0.0.0.0 --port 8000
# - 权重：把训练导出的 ONNX 放到 ../weights/ 下，或用 MODEL_PATH 指定绝对路径
# - 类别：4 类道路病害（纵向裂缝/横向裂缝/网裂/坑槽），可用 CLASSES_JSON 覆盖
# - 切片：大图（无人机高空影像）自动切块放大，小块结果做跨块 NMS 合并
# - 无权重：/health 返回 model_loaded=false；/detect 返回 503，绝不伪造检测结果
# ============================================================
import json
import os
import time

import numpy as np
from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from inference import (
    CLASSES as DEFAULT_CLASSES,
    DEFAULT_CLASS_CONF,
    UnsupportedOutputLayout,
    apply_crack_orientation,
    decode_yolo_output,
    is_vegetation,
    letterbox,
    merge_collinear_cracks,
    nms,
    plan_tiles,
)

MODEL_PATH = os.environ.get(
    "MODEL_PATH",
    os.path.join(os.path.dirname(__file__), "..", "weights", "road_damage_4cls_yolov8s_896.onnx"),
)
INPUT_SIZE = int(os.environ.get("INPUT_SIZE", "896"))
CONF_THRESHOLD = float(os.environ.get("CONF_THRESHOLD", "0.30"))
IOU_THRESHOLD = float(os.environ.get("IOU_THRESHOLD", "0.45"))
# 切片推理：TILE_SCALE<1 时裁得比输入更小，等于把画面放大，利于高空小目标
TILE_ENABLED = os.environ.get("TILE_ENABLED", "1") not in ("0", "false", "False")
TILE_SCALE = float(os.environ.get("TILE_SCALE", "0.75"))
TILE_OVERLAP = float(os.environ.get("TILE_OVERLAP", "0.2"))
# 植被过滤：俯拍画面里草地/树木容易被误判为病害，按框内绿色占比与饱和度剔除
VEG_FILTER_ENABLED = os.environ.get("VEG_FILTER", "1") not in ("0", "false", "False")
VEG_MAX_GREEN = float(os.environ.get("VEG_MAX_GREEN", "0.30"))
VEG_MAX_SATURATION = float(os.environ.get("VEG_MAX_SATURATION", "0.30"))
# 裂缝后处理：HighRPD 不区分纵横，用框内纹路方向纠偏；长裂缝跨块断裂时按共线合并
CRACK_ORIENT_ENABLED = os.environ.get("CRACK_ORIENT", "1") not in ("0", "false", "False")
CRACK_MERGE_ENABLED = os.environ.get("CRACK_MERGE", "1") not in ("0", "false", "False")
CRACK_MERGE_GAP = float(os.environ.get("CRACK_MERGE_GAP", "12"))

# 与后端 app/core/constants.py 的 CATEGORIES 保持一致
MODEL_SOURCE = os.environ.get(
    "MODEL_SOURCE",
    "本地训练 YOLOv8s（RDD2020 + Pothole + HighRPD 航拍，4 类道路病害，896 输入）"
)
CLASSES = json.loads(os.environ["CLASSES_JSON"]) if os.environ.get("CLASSES_JSON") \
    else DEFAULT_CLASSES
CLASS_CONF = dict(DEFAULT_CLASS_CONF)
if os.environ.get("CLASS_CONF_JSON"):
    CLASS_CONF.update(json.loads(os.environ["CLASS_CONF_JSON"]))

CATEGORY_OF = {
    "rock": "A", "fallen_tree": "A", "deposit": "A",
    "water": "B", "ice_snow": "B", "surface_damage": "B",
    "slope_disease": "C", "tunnel_disease": "C",
}

app = FastAPI(title="UAV-ITS AI 推理服务", version="2.0.0")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"],
                   allow_headers=["*"])

_session = None
_model_info: dict | None = None
_load_error: str | None = None


def load_model() -> None:
    """启动时预加载模型；失败只记录原因，服务照常启动，/detect 返回 503。"""
    global _session, _model_info, _load_error
    path = os.path.abspath(MODEL_PATH)
    if not os.path.exists(path):
        _load_error = f"未找到权重文件：{path}"
        return
    try:
        import onnxruntime as ort
        sess = ort.InferenceSession(path, providers=["CPUExecutionProvider"])
        _session = sess
        _model_info = {
            "path": path,
            "size_mb": round(os.path.getsize(path) / 1024 / 1024, 1),
            "input": sess.get_inputs()[0].name,
            "input_shape": list(sess.get_inputs()[0].shape),
            "output_shape": list(sess.get_outputs()[0].shape),
            "source": MODEL_SOURCE,
        }
        _load_error = None
    except Exception as e:  # 依赖缺失 / 权重损坏
        _load_error = str(e)[:300]


load_model()


@app.get("/health")
def health():
    return {
        "service": "uav-its-ai-service",
        "version": "2.0.0",
        "model_loaded": _session is not None,
        "model": _model_info,
        "model_source": MODEL_SOURCE,
        "model_license": "本地训练权重",
        "output_layout": _model_info["output_shape"] if _model_info else None,
        "load_error": _load_error,
        "classes": CLASSES,
        "class_conf": CLASS_CONF,
        "input_size": INPUT_SIZE,
        "conf_threshold": CONF_THRESHOLD,
        "iou_threshold": IOU_THRESHOLD,
        "tiling": {"enabled": TILE_ENABLED, "tile_scale": TILE_SCALE,
                   "overlap": TILE_OVERLAP},
        "veg_filter": {"enabled": VEG_FILTER_ENABLED, "max_green": VEG_MAX_GREEN,
                       "max_saturation": VEG_MAX_SATURATION},
        "crack_post": {"orient": CRACK_ORIENT_ENABLED, "merge": CRACK_MERGE_ENABLED,
                       "merge_gap": CRACK_MERGE_GAP},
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
async def detect(file: UploadFile = File(...), conf: float | None = Form(None),
                 iou: float = Form(IOU_THRESHOLD), include_suspect: bool = Form(True)):
    """单张影像推理，返回归一化 bbox（0~1）、像素尺寸与统一类别字典中的类别名。

    大图会按 TILE_SCALE 切块放大推理，跨块结果按类别做 NMS 合并。
    conf 显式传入时对所有类别生效；未传时使用分类别阈值 CLASS_CONF
    （裂缝目标细长、模型置信偏低，单独放宽）。
    """
    _require_model()
    import cv2

    data = await file.read()
    frame = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)
    if frame is None:
        raise HTTPException(400, "图片解码失败，请确认文件为有效 JPEG/TIFF 影像")

    conf_value = CONF_THRESHOLD if conf is None else float(conf)
    conf_map = CLASS_CONF if conf is None else None

    # 低置信兜底：低于主阈值的候选不直接丢弃，标记为「疑似」交由人工复核
    SUSPECT_RATIO = 0.5          # 疑似阈值 = 主阈值 × 0.5
    SUSPECT_MAX_PER_CLASS = 2    # 每类最多保留的疑似框
    SUSPECT_MAX_TOTAL = 6        # 疑似框总数上限

    def main_threshold(cls_name: str) -> float:
        if conf is None:
            return float(CLASS_CONF.get(cls_name, CONF_THRESHOLD))
        return conf_value

    decode_conf = conf_value * (SUSPECT_RATIO if include_suspect else 1.0)
    decode_map = None
    if conf_map is not None and include_suspect:
        decode_map = {k: max(0.01, v * SUSPECT_RATIO) for k, v in conf_map.items()}

    t0 = time.time()
    height, width = frame.shape[:2]
    if TILE_ENABLED:
        tile_px = max(64, int(round(INPUT_SIZE * TILE_SCALE)))
        tiles = plan_tiles(width, height, tile_px, TILE_OVERLAP)
    else:
        tiles = [(0, 0, width, height)]

    raw = []
    try:
        for x0, y0, x1, y1 in tiles:
            inp, meta = letterbox(frame[y0:y1, x0:x1], INPUT_SIZE)
            outputs = _session.run(None, {_model_info["input"]: inp})  # type: ignore[index]
            raw.extend(decode_yolo_output(outputs[0], meta, CLASSES, decode_conf, iou,
                                          conf_map=decode_map, offset=(x0, y0)))
    except UnsupportedOutputLayout as exc:
        raise HTTPException(503, str(exc)) from exc

    total_area = float(width * height)
    main_raw = [d for d in raw if d["conf"] >= main_threshold(d["cls"])]
    suspect_raw = [d for d in raw if d["conf"] < main_threshold(d["cls"])] if include_suspect else []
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
        item = {
            "cls": d["cls"], "category": "B", "conf": round(d["conf"], 4),
            "bbox": [round(x1 / width, 4), round(y1 / height, 4),
                     round(bw / width, 4), round(bh / height, 4)],
            "area": round(bw * bh / total_area, 4),
            "width_px": round(bw, 1), "height_px": round(bh, 1),
            "area_ratio": round(bw * bh / total_area, 4),
        }
        if suspect:
            item["suspect"] = True
        return item

    detections = [pack(d, False) for d in kept]

    if suspect_raw:
        per_cls: dict[str, int] = {}
        picked: list[dict] = []
        for d in sorted(nms(suspect_raw, iou), key=lambda x: x["conf"], reverse=True):
            n = per_cls.get(d["cls"], 0)
            if n >= SUSPECT_MAX_PER_CLASS:
                continue
            per_cls[d["cls"]] = n + 1
            picked.append(d)
            if len(picked) >= SUSPECT_MAX_TOTAL:
                break
        detections.extend(pack(d, True) for d in picked)

    detections.sort(key=lambda d: (bool(d.get("suspect")), -d["conf"]))
    return {"width": width, "height": height, "tile_count": len(tiles),
            "elapsed_ms": round((time.time() - t0) * 1000, 1), "detections": detections}


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=int(os.environ.get("PORT", 8000)))
