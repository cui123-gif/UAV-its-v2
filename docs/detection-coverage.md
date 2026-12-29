# 巡检病害检测与跟踪验收

## GitHub 现成权重复核（2026-11-28）

已核对仓库实际文件树、训练类别与许可；公开仓库中“训练命令使用 `best.pt`”不等于仓库提供了训练后的 `best.pt`。当前七类模型继续作为系统默认模型，不能仅凭其他项目在自身数据集上的指标替换。

| 仓库 | 实际可取得的权重 | 与本系统类别的关系 | 结论 |
| --- | --- | --- | --- |
| [ethical0101/RDD-YOLO](https://github.com/ethical0101/RDD-YOLO) | GitHub 有五个 YOLO26 `.pt` 检查点；仓库声明 AGPL-3.0 | 仅覆盖纵裂、横裂、网裂、坑槽；自定义网络导出与本服务 ONNX 格式仍须复核 | 可作为四类路面候选，不会补齐其他病害 |
| [satwik-shreshth/pothole-detection-edge-yolov8n](https://github.com/satwik-shreshth/pothole-detection-edge-yolov8n) | GitHub 有 `best.onnx`（12,265,229 字节）、`best.pt`；仓库 MIT | 仅坑槽，训练源为近地面坑槽数据；作者报告验证召回约 0.886，非本系统航拍测试 | 适合离线对照；本次下载中断，未通过本机完整性和航拍评测，未接入 |
| [Pranav770/SIH](https://github.com/Pranav770/SIH) | GitHub 有 `sih_model/models/best.onnx` 和 `best.pt` | 含 `floodwater`、`landslide`，但为灾害救援场景；其滑坡验证集仅 37 个框 | 仓库无明确 LICENSE，先不部署或再分发；类别也不能直接等同道路积水、滑坡堆积 |
| [collabdoor/road-anomaly-detection](https://github.com/collabdoor/road-anomaly-detection) | GitHub 有 52 MB 的训练后 `best.pt`；仓库 Apache-2.0 | 主模型的七类包括车辆、行人、减速带，裂缝是笼统类别 | 无法替代系统的七类细分模型 |
| [anilsjr/RailSafe-Vision](https://github.com/anilsjr/RailSafe-Vision) | 仓库只有通用 `yolo11s.pt`，自训倒伏树木权重指向外部下载 | 铁路场景，与公路巡检视角不同 | 未取得可核验的倒伏树木权重；仓库也无明确 LICENSE |

复用门槛：下载完整权重并记录 SHA-256；核验模型嵌入的类别索引、输入与输出形状；先在按航次或路段隔离的本系统测试集上逐类计算召回和误报，再决定是否将候选模型作为额外推理服务。当前没有任何一个已核验的 GitHub 权重能直接覆盖需求全部类别。

AI 服务现支持 `weights/external-models.json` 中列出的额外 ONNX 目标检测模型并行推理；图片和视频帧共用同一接入，`/health` 报告实际加载与错误，入库检测保留 `source_model_id`。用旧版 GitHub 四类 ONNX 在隔离清单中完成了真实加载演练：主模型与补充模型同时就绪，图片和双帧视频接口均返回 200。该旧版模型在本系统航拍测试上 F1 只有 0.015，未进入默认清单。默认清单当前为空，因为上述新候选尚未完成本系统航拍测试，详见 [接入说明](../weights/README.md)。

类别依据为《无人机巡检交通设施巡检系统-软件需求规格说明书》FR-05 至 FR-08 和《系统设计说明书（终版）》附录 A。原设计的细分类别与系统已发布的类别编号有重叠，训练标签使用下表的业务键。历史记录继续按原业务键解释。

| 终版设计 | 用于训练的业务键 |
| --- | --- |
| A1 落石、滚石 | `rock` |
| A2 倒伏树木、断枝 | `fallen_tree` |
| A3 滑坡体、泥石流堆积 | `deposit` |
| A4 其他道路障碍物 | `other_obstacle` |
| B1 水淹、积水路段 | `water` |
| B2 路面结冰、积雪 | `road_ice`、`road_snow` |
| B3 路面结构损坏 | `pothole`、`longitudinal_crack`、`transverse_crack`、`alligator_crack` |
| C1 边坡滑塌、危岩 | `slope_collapse`、`unstable_rock` |
| C2 防护网、挡墙破损 | `protective_net_damage`、`retaining_wall_damage` |
| C3 隧道口及洞内病害 | `tunnel_portal_disease`、`tunnel_lining_crack` |

危害分级、风险评估和养护决策沿用后端评估流程。跟踪编号的作用域是单个视频巡检任务。同一编号贯穿带标注视频、关键帧和检测详情。跟踪质量验收需要连续视频和逐帧轨迹标注。

## 七类 YOLO11n 验证模型

模型输入为 512×512，使用 2,255 张训练图、494 张验证图和 527 张留出测试图。先在 RDD2022 路面数据上提高输入分辨率并微调类别权重，再加入积水和隧道数据继续训练 8 轮，最后加入黑冰数据训练 5 轮。部署权重支持动态批量，权重文件 SHA-256 为 `23b9f04076e3cf26fdc43de2404a1259fafc67c1ccfff659f4ad54a71c1755b7`。

| 模型标签 | 测试框数 | 精确率 | 召回率 | 需求验收 |
| --- | ---: | ---: | ---: | --- |
| 纵向裂缝 | 232 | 62.1% | 68.5% | 未达标 |
| 横向裂缝 | 200 | 71.4% | 66.0% | 未达标 |
| 网裂 | 44 | 72.7% | 18.2% | 未达标 |
| 坑槽 | 128 | 67.9% | 71.1% | 未达标 |
| 积水 | 158 | 24.3% | 27.2% | 未达标 |
| 隧道衬砌裂缝 | 42 | 61.4% | 64.3% | 未达标 |
| 路面结冰 | 28 | 90.9% | 35.7% | 未达标 |

总体框级 F1 为 0.570，mAP@0.5 为 0.494，mAP@0.5:0.95 为 0.312。落石、倒伏树木、滑坡堆积、其他障碍物、积雪、边坡滑塌、危岩、防护网破损、挡墙破损、隧道口病害缺少符合本次选取条件的标注，尚未纳入该模型。训练检查点、验证阈值和完整逐类结果位于 `training_data/runs/road_inspection_yolo11n_7/`。

后端联调使用该 ONNX 在本机隔离的 CPU 推理服务和临时 SQLite 数据库中处理测试片段。300 帧用时 10.37 秒，输出 300 帧带框 MP4，入库 5 张阳性关键帧，9 条检测都返回跟踪编号。测试片段由 RDD2022 图像组成，可验证推理、落库和导出链路。

## 评测口径

使用独立测试集按类别做框匹配，匹配 IoU 为 0.5。需求规定落石、倒伏树木、积水各自的召回率至少为 90%，误报率至多为 15%，其他类别的召回率至少为 80%。误报率按 `FP / (TP + FP)` 计算。没有对应标注支持时，该类别的需求验收状态为未评测。

模型类别顺序从 ONNX 导出元数据加载，并与安装时的元数据校验。AI 服务与系统的「模型管理」页面显示当前模型覆盖及缺失的类别。默认推理使用在验证集标定的逐类阈值，单张检测可在影像管理显式指定统一阈值。

## 数据来源

- **路面坑槽和裂缝**使用 RDD2022 China Drone 的 1,675 张训练图、349 张验证图和 377 张测试图。训练采用该来源提供的四类框标注。 [RDD2022 作者仓库](https://github.com/sekilab/RoadDamageDetector) · [本机使用的 YOLO 导出](https://huggingface.co/datasets/dronefreak/RDD2022)
- **积水**使用 FloodNet 中的 `Road-flooded` 掩膜连通区域生成检测框，从原训练、验证、测试集合各取 300、80、80 张。每个集合含等量的洪水道路与有可见道路的对照图。原数据为 CDLA-Permissive-1.0，本机使用的尺寸为 256×192，主要反映航拍水淹道路。 [FloodNet 作者仓库](https://github.com/BinaLab/FloodNet-Supervised_v1.0)
- **隧道衬砌裂缝**使用 CTCD 实拍近距离图像，将裂缝掩膜外接框转换为目标框。以作者验证集作测试，从训练池排除同前缀图块后按图块前缀拆分，得到 180、37、42 张图。公开数据缺少隧道编号，是否跨隧道独立尚未验证。 [CTCD 作者数据与 CC BY 4.0 许可](https://huggingface.co/datasets/shiweiluo99/tunnel-crack-segmentation-dataset)
- **路面结冰**使用户外黑冰数据的真实 RGB 影像和作者标注框，按整组场景取 100、28、28 张正例，对各集合做精确和近似重复检查。各组来自同一校园，验收仅反映该来源内不同拍摄场景。 [黑冰数据与 CC BY 4.0 许可](https://zenodo.org/records/10428765)

已检索的道路落石、倒伏树木和道路抛洒物项目需要 Roboflow Key 才能下载标注。山区公路滑坡堆积数据及实际挡墙裂缝数据需要联系作者。查到的边坡防护网公开标注用于识别设施本身，缺少具体破损的监督标签。 [倒伏树木](https://universe.roboflow.com/hazard-detection-kzrtt/fallen-tree-e4f2f) · [落石](https://universe.roboflow.com/mannequin/rocks-9e3z8) · [道路抛洒物](https://universe.roboflow.com/aginas-workspace/highway-debris-19mgq) · [山区公路滑坡数据说明](https://doi.org/10.1016/j.srs.2026.100444) · [挡墙裂缝数据说明](https://www.nature.com/articles/s41598-025-90174-1)

## 可复现训练

训练入口 `ai-service/train_drone_model.py --data <data.yaml>` 接收本地 YOLO 目标检测数据。使用 `--full-taxonomy` 可在训练前检查需求对应的 17 个模型标签是否在训练、验证和测试中各有标注。项目数据采用 `images/{train,valid,test}` 与同名 `labels` 目录，每张已核实的阴性图对应一个空标注文件。按独立巡检航次、路段或隧道拆分数据，避免近邻视频帧跨集合。合并命令 `ai-service/merge_yolo_datasets.py` 保留来源拆分并拒绝跨集合的完全重复图片。

验证集阈值标定用 `ai-service/evaluate_onnx.py <model.onnx> --data <data.yaml> --split valid --calibrate --output <calibration.json>`。测试集验收用 `--split test --thresholds <calibration.json> --output <test.json>`。安装时用 `ai-service/install_trained_model.py <model.onnx> --thresholds <calibration.json>` 写入权重及配套元数据。

### 积水专项复测

固定 `training_data/road_inspection_multi_ice/data.yaml` 的既有切分、158 个测试目标框和
IoU 0.5 匹配规则。只在验证集用 F₂ 标定候选阈值，再在原留出集复测。增强组使用
Compose 默认的 `enhanced` 配置，由 `ai-service/evaluate_service.py --split test`
调用实际批量推理函数进行评估。

| 配置 | 阈值 | 积水召回 | 积水误报占比 | 需求验收 |
| --- | ---: | ---: | ---: | --- |
| 七类基础模型，原标定基线 | 0.35 | 27.2% | 75.7% | 未达标 |
| 七类基础模型，验证集 F₂ 标定 | 0.30 | 28.5% | 80.5% | 未达标 |
| Compose 默认增强配置 | 0.75 | 33.5% | 30.3% | 未达标 |
| 需求门槛 | — | ≥90% | ≤15% | — |

增强配置在 527 张留出图上得到 53 个真阳性、23 个假阳性和 105 个漏检。
评测覆盖现有公开样本来源，实际巡检跨航次和跨路段表现还需用独立现场样本验证。
当前保持部署阈值。下一轮优先复核掩膜转框质量，并采集带浅积水、潮湿路面、反光与阴影的
现场正负例。标注阶段记录航次与路段，再按组切分，分别验收召回和误报。
