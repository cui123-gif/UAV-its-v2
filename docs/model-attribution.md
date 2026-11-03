# 道路病害演示模型来源

- 上游项目：[VivekVagale/road-hazard](https://github.com/VivekVagale/road-hazard)
- 固定版本：`gh-pages` 提交 `51d35397be11a3bf0ff9c11270540a424f418647`
- 模型文件：`https://vivekvagale.github.io/road-hazard/models/yolo11n.onnx`
- 文件大小：`10607022` 字节
- SHA-256：`a93a8e1735aaf6cd502d13be54684b6335eb8cca1eec270d053e43550531e1f9`
- 上游仓库声明 MIT 许可。训练数据为 RDD2022 India 子集，原始数据集为 CC BY 4.0。
- 类别：纵向裂缝、横向裂缝、网裂、坑槽。上游报告 YOLO11n 50 epochs 的测试集 mAP@0.5 为 0.386。

该模型主要由车载道路图像训练，未经过本系统无人机视角的独立验证。当前用于流程联调与辅助提示；漏检、误检均需人工复核。模型未覆盖落石、积水、边坡等其他系统类别，不能将“未检出”解释为道路安全。
