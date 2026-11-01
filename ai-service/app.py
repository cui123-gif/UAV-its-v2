# ============================================================
# UAV-ITS v2 AI 推理服务（真实推理，无任何模拟兜底）
#
# - 启动：uvicorn app:app --host 0.0.0.0 --port 8000
# - 权重：把训练导出的 ONNX 放到 ../weights/ 下，或用 MODEL_PATH 指定绝对路径
# - 类别：与后端 constants.py 保持一致，可用 CLASSES_JSON 覆盖（训练类别变了不用改代码）
# - 无权重：/health 返回 model_loaded=false；/detect 返回 503，绝不伪造检测结果
# ============================================================
import json
import os
import time

import numpy as np
from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware

MODEL_PATH = os.environ.get(
    "MODEL_PATH", os.path.join(os.path.dirname(__file__), "..", "weights", "uav_its.onnx")
)
INPUT_SIZE = int(os.environ.get("INPUT_SIZE", "640"))
CONF_THRESHOLD = float(os.environ.get("CONF_THRESHOLD", "0.35"))
IOU_THRESHOLD = float(os.environ.get("IOU_THRESHOLD", "0.45"))

# 与后端 app/core/constants.py 的 CATEGORIES 保持一致
DEFAULT_CLASSES = [
    "rock", "fallen_tree", "deposit", "water",
    "ice_snow", "surface_damage", "slope_disease", "tunnel_disease",
]
CLASSES = json.loads(os.environ["CLASSES_JSON"]) if os.environ.get("CLASSES_JSON") \
    else DEFAULT_CLASSES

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
        "load_error": _load_error,
        "classes": CLASSES,
        "input_size": INPUT_SIZE,
        "conf_threshold": CONF_THRESHOLD,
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
async def detect(file: UploadFile = File(...), conf: float = Form(CONF_THRESHOLD),
                 iou: float = Form(IOU_THRESHOLD)):
    """单张影像推理，返回归一化 bbox（0~1）与统一类别字典中的类别名。"""
    _require_model()
    import cv2

    data = await file.read()
    frame = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)
    if frame is None:
        raise HTTPException(400, "图片解码失败，请确认文件为有效 JPEG/TIFF 影像")

    H, W = frame.shape[:2]
    t0 = time.time()
    inp = cv2.dnn.blobFromImage(frame, 1 / 255.0, (INPUT_SIZE, INPUT_SIZE), swapRB=True)
    outputs = _session.run(None, {_model_info["input"]: inp})  # type: ignore[index]
    elapsed = round((time.time() - t0) * 1000, 1)

    preds = np.array(outputs[0])[0]  # 兼容 [1,N,84] 与 [N,84]
    if preds.ndim == 3:
        preds = preds[0]

    boxes, scores, labels = [], [], []
    for p in preds:
        if len(p) < 6:
            continue
        cls_scores = p[4:]
        score = float(np.max(cls_scores))
        if score < conf:
            continue
        label = int(np.argmax(cls_scores))
        cx, cy, w, h = p[0] * W, p[1] * H, p[2] * W, p[3] * H
        boxes.append([cx - w / 2, cy - h / 2, w, h])
        scores.append(score)
        labels.append(label)

    dets = []
    for i in _nms(boxes, scores, iou):
        x, y, w, h = boxes[i]
        cls = CLASSES[labels[i]] if labels[i] < len(CLASSES) else f"class_{labels[i]}"
        dets.append({
            "cls": cls,
            "category": CATEGORY_OF.get(cls),
            "conf": round(float(scores[i]), 4),
            "bbox": [round(float(x) / W, 4), round(float(y) / H, 4),
                     round(float(w) / W, 4), round(float(h) / H, 4)],
            "area": round(float(w) * float(h) / (W * H), 4),
        })

    return {"width": W, "height": H, "elapsed_ms": elapsed, "detections": dets}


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
