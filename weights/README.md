# 模型权重目录（.onnx 文件不入库）

## 放权重

当前默认使用经校验的开源道路病害 YOLO11n 模型。首次在本地或部署前执行：

```bat
ai-service\.venv\Scripts\python.exe ai-service\download_model.py
```

脚本校验固定的 SHA-256，保存为 `uav_its.onnx`，该文件不入库。自有模型必须符合 YOLO11 的 `4+类别数` 输出格式，且需通过 `MODEL_PATH` 与 `CLASSES_JSON` 配置类别顺序。

```bat
set MODEL_PATH=E:\your\model.onnx
uvicorn app:app --host 0.0.0.0 --port 8000
```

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
