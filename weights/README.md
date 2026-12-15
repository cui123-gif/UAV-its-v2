# 模型权重目录

## 当前权重（已入库）

`road_damage_4cls_yolov8s_896.onnx` —— 本地训练的 YOLOv8s + P2 小目标检测头，896 输入，4 类（纵向裂缝/横向裂缝/网裂/坑槽），42 MB。

它已提交到本仓库，clone 后无需任何下载即可推理；`ai-service/app.py` 的默认 `MODEL_PATH` 就是它。要换成别的权重时用环境变量覆盖：

```bat
set MODEL_PATH=E:\your\model.onnx
uvicorn app:app --host 0.0.0.0 --port 8000
```

`.gitignore` 里 `*.onnx` 默认不入库，仅白名单放行这一份 4 类模型（见 `!weights/road_damage_4cls_yolov8s_896.onnx`）。

## 开源兜底模型（可选，非默认）

`download_model.py` 会下载经 SHA-256 校验的 MIT 道路病害模型到 `uav_its.onnx`。它**不是**默认权重，只有显式设置 `MODEL_PATH=weights/uav_its.onnx` 时才会用到，且需符合 YOLO 的 `4+类别数` 输出格式。

## 类别对齐

当前模型输出四类：纵向裂缝、横向裂缝、网裂、坑槽，均已映射到后端 `backend/app/core/constants.py`。
若你训练时的类别顺序不同，用 `CLASSES_JSON` 覆盖（按你模型输出的类别索引顺序）：

```bat
set CLASSES_JSON=["longitudinal_crack","transverse_crack","alligator_crack","pothole"]
```

## 无权重时的行为（设计要求）

- `GET /health` → `model_loaded: false` + `load_error` 说明原因
- `POST /detect` → **503**，提示"模型未加载"
- 不返回任何模拟/伪造检测结果（旧版本 v1 的模拟模式已彻底删除）

更换模型时，先在独立样本集上检查预处理、输出布局、类别映射和实际召回情况。
