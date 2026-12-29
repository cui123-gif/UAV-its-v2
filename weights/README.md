# 模型权重目录

## 默认七类模型

默认按 `inspection_7cls.enhanced.json` 加载七类主模型 `inspection_7cls.onnx`（512）和同源微调的 `inspection_specialist.onnx`（448），另加载 `ice26.onnx` 和 `flood_dino.onnx`。可通过 `DETECTION_PROFILE=ensemble` 切回上一版。请保留主模型元数据，按配置验证 SHA-256。设置 `DETECTION_PROFILE=precision` 或 `balanced` 可切回旧单模型配置。详见 [视觉增强实测](../docs/视觉增强实测.md)。

## 可选四类航拍模型

`road_damage_4cls_yolov8s_896.onnx` —— 本地训练的 YOLOv8s + P2 小目标检测头，896 输入，4 类（纵向裂缝/横向裂缝/网裂/坑槽），42 MB。

可通过环境变量 MODEL_PATH 切换到四类权重，自动启用切片、植被过滤和裂缝后处理。

```bat
set MODEL_PATH=E:\your\model.onnx
uvicorn app:app --host 0.0.0.0 --port 8000
```

`.gitignore` 里 `*.onnx` 默认不入库，仅白名单放行这一份 4 类模型（见 `!weights/road_damage_4cls_yolov8s_896.onnx`）。

## 开源兜底模型（可选，非默认）

`download_model.py` 会下载经 SHA-256 校验的 MIT 道路病害模型到 `uav_its.onnx`。它**不是**默认权重，只有显式设置 `MODEL_PATH=weights/uav_its.onnx` 时才会用到，且需符合 YOLO 的 `4+类别数` 输出格式。

自有模型采用 YOLO 检测模型的 `4+类别数` 输出格式。安装脚本会试运行 ONNX 并写入类别顺序、输入尺寸、置信度阈值和校验值。可用 `MODEL_PATH` 改用其他已安装的权重。

## 接入 GitHub 已训练模型

系统支持将多个**已核验的 ONNX 目标检测模型**作为补充模型，与主模型同时推理。图片 `/detect` 和视频帧 `/detect-batch` 都使用同一清单，重复的同类框按交并比去重。默认清单 `weights/external-models.json` 为空，因此不改变当前检测结果。可用 `EXTRA_MODELS_MANIFEST` 指向另一个清单；修改后重启 AI 服务。

1. 从模型作者的仓库下载完整 ONNX 到 `weights/candidates/`，核对仓库实际许可和训练类别；`.pt` 不放进在线推理进程。Windows 用 `Get-FileHash .\weights\candidates\模型.onnx -Algorithm SHA256` 取得摘要。
2. 在 `external-models.json` 的 `models` 数组添加条目。例如单类坑槽模型：

```json
{
  "id": "pothole-candidate",
  "path": "candidates/pothole.onnx",
  "sha256": "替换为权重文件的64位SHA256",
  "source": "https://github.com/作者/仓库及固定提交",
  "license": "核实后的许可及数据来源",
  "classes": ["pothole"],
  "class_map": {"pothole": "pothole"},
  "input_size": 640,
  "conf_threshold": 0.25,
  "enabled": true
}
```

`classes` 必须严格按模型训练输出索引排列；若 ONNX 嵌入了类别元数据，启动时还会逐项比对。`class_map` 必须把每个源标签明确映射到系统业务类别。比如灾害救援模型的 `floodwater` 不能未经道路积水样本验证便等同于 `water`。

3. 用同航拍视角、独立路段或航次的标注测试集验证逐类召回和误报；通过后才设 `enabled: true`。重启 AI 服务并查看 `/health` 的 `extra_models`、`extra_model_errors` 和 `classes`。有权重损坏、摘要不符、类别错位或输出形状错误时，该候选不会参与推理，错误显示在健康状态。生产数据库需先执行 `alembic upgrade head`，补充模型检测会把清单 `id` 写入 `detections.source_model_id`，不会错误归到主模型版本。

「模型管理」页面中的版本登记和台账默认标记只维护数据库记录，不会热切换 AI 进程内的权重；以 `/health` 显示的真实已加载模型为准。GitHub 候选筛选与验收边界见 [检测验收记录](../docs/detection-coverage.md)。

## 类别对齐

加载时使用训练导出记录的类别索引，并与同名元数据中的类别顺序核对。对于未嵌入类别索引的旧模型，可按训练索引提供 `CLASSES_JSON`。后端类别映射见 `backend/app/core/constants.py`。

## 无权重时的行为（设计要求）

- `GET /health` → `model_loaded: false` + `load_error` 说明原因
- `POST /detect` → **503**，提示"模型未加载"
- 不返回任何模拟/伪造检测结果（旧版本 v1 的模拟模式已彻底删除）

更换模型时，先在独立样本集上检查预处理、输出布局、类别映射和实际召回情况。
