# 无人机道路病害模型：来源、训练与适用范围

当前模型、逐类指标和数据来源见 [巡检病害检测与跟踪验收](detection-coverage.md)。

## 416 像素路面四类基线

- 训练数据：[RDD2022 China Drone YOLO 导出](https://huggingface.co/datasets/dronefreak/RDD2022)，对应 [RDD2022 原项目](https://github.com/sekilab/RoadDamageDetector)。本次使用 1,675 张训练图、349 张验证图、377 张独立测试图。该 Hugging Face 导出声明 CC BY-SA 4.0。
- 基础权重：Ultralytics YOLO11n 预训练权重。Ultralytics 对其模型和软件采用 AGPL-3.0 或企业许可；商用、分发与网络服务部署前需确认许可证义务。
- 本机训练：RTX 3050 4 GB，输入 416×416。由于显存限制，禁用 cuDNN、AMP 和 mosaic；先训练 12 个 epoch，再从最佳权重以低学习率微调 5 个 epoch。训练脚本为 `ai-service/train_drone_model.py`，数据下载脚本为 `ai-service/download_drone_dataset.py`。
- 导出后的动态批量 ONNX 基线位于 `weights/uav_its_rdd416.onnx`。SHA-256 为 `be54b19b972346958944805930a906a6d8bff5eb78945297bb9c2005c4ef7f0a`，运行参数位于同名的 `.metadata.json` 文件。权重文件不提交到 Git。
- 类别：纵向裂缝、横向裂缝、网裂、坑槽。未覆盖落石、积水、边坡、隧道等其他系统类别。

## 效果与速度

在未参与训练的 377 张 China Drone 测试图上，Ultralytics 验证 mAP@0.5 为 0.536，mAP@0.5:0.95 为 0.310。使用本系统 ONNX 后处理、置信度 0.25、IoU 0.5 的逐框匹配：TP 394、FP 230、FN 210，精确率 0.631、召回率 0.652、F1 0.642。原车载模型在同一测试集为 TP 5、FP 70、FN 599，F1 0.015。可用 `ai-service/evaluate_onnx.py` 重算。

本机 CUDA 服务对 300 帧、30 FPS、640×640 的测试视频，完整后端任务耗时 11.35 秒（视频时长 10 秒，1.14 倍实时）。测试视频由独立测试集图像组成，测量包含解码、逐帧检测、跟踪标识、MP4 编码、关键帧入库；不代表真实飞行录像的检测质量。CPU 或其他分辨率、帧率、硬件下速度可能不同。

## 本机复现

1. 安装与本机 CUDA 版本匹配的 PyTorch，再安装 `ai-service/requirements-training.txt`；GPU 推理还需安装与 CUDA 版本匹配的 `onnxruntime-gpu`（本机为 1.18.1、CUDA 11.6）。本机训练环境位于仓库根目录 `.training-venv`。
2. 运行 `python ai-service/download_drone_dataset.py`，下载图像及 YOLO 标签到 `training_data/rdd2022_china_drone`。
3. 运行 `python ai-service/train_drone_model.py --epochs 12 --batch 16 --imgsz 416 --name china_drone_yolo11n`。在训练中观察验证集效果，保留最佳 checkpoint。
4. 如需进一步微调，运行 `python ai-service/train_drone_model.py --model training_data/runs/china_drone_yolo11n/weights/best.pt --epochs 5 --batch 4 --imgsz 416 --lr0 0.0001 --name china_drone_yolo11n_finetune`。
5. 运行 `python ai-service/install_trained_model.py training_data/runs/china_drone_yolo11n_finetune/weights/best.onnx --input-size 416`，重启 AI 服务并检查 `/health` 中 `provider` 为 `CUDAExecutionProvider`。

## 旧版车载模型

原流程使用 [VivekVagale/road-hazard](https://github.com/VivekVagale/road-hazard) 的 India RDD2022 模型，来自 `gh-pages` 提交 `51d35397be11a3bf0ff9c11270540a424f418647`，模型 SHA-256 为 `a93a8e1735aaf6cd502d13be54684b6335eb8cca1eec270d053e43550531e1f9`。安装新权重时，本机旧权重备份为 `weights/uav_its_original.onnx`。旧模型的车载视角与无人机画面差异很大，故替换为当前模型。

模型输出仅用于辅助巡检；漏检、误检仍需人工复核，不能将“未检出”解释为道路安全。
