# 模型权重目录（.onnx 文件不入库）

## 放权重

把你训练导出的 ONNX 模型放到本目录，命名 `uav_its.onnx`，或用环境变量指定：

```bat
set MODEL_PATH=E:\your\model.onnx
uvicorn app:app --host 0.0.0.0 --port 8000
```

## 类别对齐

本目录服务的类别必须与后端 `backend/app/core/constants.py` 的 CATEGORIES 一致。
若你训练时的类别顺序不同，用 `CLASSES_JSON` 覆盖（按你模型输出的类别索引顺序）：

```bat
set CLASSES_JSON=["rock","fallen_tree","deposit","water","ice_snow","surface_damage","slope_disease","tunnel_disease"]
```

## 无权重时的行为（设计要求）

- `GET /health` → `model_loaded: false` + `load_error` 说明原因
- `POST /detect` → **503**，提示"模型未加载"
- 不返回任何模拟/伪造检测结果（旧版本 v1 的模拟模式已彻底删除）

## 训练建议（你的 BD-YOLO 数据集）

```bat
yolo detect train data=BD-YOLO/data.yaml model=yolov8n.pt imgsz=640 epochs=100
yolo export model=runs/detect/train/weights/best.pt format=onnx opset=12
```

导出后用 `onnxruntime` 做一次数值一致性校验（输出误差 < 1e-3）再上线。
