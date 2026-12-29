# UAV-ITS v2 · 无人机交通设施巡检系统（正式版）

本机三账号联调、密钥配置、七类模型评测及部署步骤见 [三角色演示](docs/三角色演示.md)。

项目设计说明见 [系统设计文档（架构设计与详细设计）](docs/系统设计文档.md)，包含源码核对后的数据模型、接口、状态机与部署边界。

> 依据《无人机巡检交通设施巡检系统-软件需求规格说明书》重构的生产可用版本。
> 业务库不写入任何模拟检测结果：所有业务数据必须由真实录入或真实 AI 推理产生。首页飞行态势仅用于界面演示，并明确标注“场景演示 · 非实时飞控数据”。

| 项 | 值 |
| --- | --- |
| 前端 | Vue 3 + Vite 5 + Element Plus + Pinia + ECharts + Leaflet + Esri 卫星影像 |
| 后端 | FastAPI + SQLAlchemy 2.0 + Pydantic v2 + PyMySQL |
| 数据库 | MySQL 8.0（库 `uav_its`，utf8mb4） |
| AI 服务 | FastAPI + ONNXRuntime（无权重即 503，绝不伪造结果） |
| 认证 | bcrypt(cost 12) 密码哈希 + JWT(HS256)，access 2h / refresh 7d 旋转 |

---

## 一、与旧原型 `../uav-its` 的关系

| 目录 | 定位 |
| --- | --- |
| `uav-its/` | **原型交付物**，纯静态 HTML/JS 演示，数据为前端写死的模拟数据。已归档，不再维护。 |
| `uav-its-v2/` | **正式版**，前后端分离 + 真实数据库 + 真实权限 + 真实 AI 接入点。当前工作目录。 |

原型中"角色划分不清、职责雷同、数据全为模拟、头像下拉被遮挡"四类问题，在 v2 中逐一解决：

| 原型问题 | v2 解决方式 |
| --- | --- |
| 角色切换是前端假切换 | 账号密码登录 + JWT，后端 `require_perm()` 逐接口鉴权，前端隐藏按钮 + 后端 403 双保险 |
| 5 个角色职责雷同 | 5 套**专属工作台**（不同待办、不同指标、不同快捷入口），14 个权限点严格切分 |
| 数据全是模拟 | 删除全部 mock/random；空库启动，唯一初始数据是 1 个 admin 账号 |
| 头像下拉显示不全 | 新布局 z-index 统一为 topbar 1100 < toast 1200 < mask 1300 < AI 1400，下拉不被遮挡 |

---

## 二、数据存储方案（重点）

### 2.1 存什么、存哪儿

```
MySQL  uav_its                    ← 只存结构化元数据（17 张表）
本地磁盘 backend/uploads/        ← 检出关键帧与普通影像
本地磁盘 backend/private_uploads/ ← 原始飞行视频（不做静态公开挂载）
```

**原则：大文件不进数据库。** 库里只存相对路径 + SHA-256，避免数据库膨胀、备份困难。

影像落盘规则：

```
backend/uploads/{YYYYMM}/{任务编号}/{uuid}.{ext}
```

例：`backend/uploads/202611/T20261101001/3f2a...c1.jpg`

数据库 `images` 表对应字段：`storage_path`（相对路径）、`checksum`（SHA-256）、`size_bytes`、`width/height`、`shoot_time`、`gps_lng/gps_lat`。
访问时后端为每张影像签发五分钟有效的 URL；`/uploads` 不再是公开静态目录，未签名、过期或篡改的链接会被拒绝。

### 2.2 需要什么数据库

**MySQL 8.0 及以上**（用到窗口函数与 `utf8mb4_0900_ai_ci` 排序规则）。

本机开发首次使用，可用 root 执行一次（建库 + 开发账号，**不要**让应用用 root 连库）。生产 Docker 部署使用独立随机口令，无需执行此脚本：

```bash
mysql -u root -p < deploy/init_db.sql
```

脚本内容等价于：

```sql
CREATE DATABASE IF NOT EXISTS uav_its
  CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci;
CREATE USER IF NOT EXISTS 'uav_its'@'%' IDENTIFIED BY 'uavits_dev_2026';
GRANT ALL PRIVILEGES ON uav_its.* TO 'uav_its'@'%';
```

**17 张表不需要手工建** —— 表结构由 Alembic 版本化迁移管理：

```bash
cd backend
.venv/Scripts/python.exe -m alembic upgrade head   # 空库建表 / 升级到最新版本
```

开发环境（`APP_ENV=dev`）后端启动时仍会 `create_all` 兜底建表；生产容器启动前强制先执行 `alembic upgrade head`。
**由旧版 `create_all` 建出的既有数据库**首次接入迁移时，先备份并比对现有表结构与 Alembic 版本，再用 `alembic stamp <与表结构匹配的版本>` 建立基线并执行 `alembic upgrade head`。已由 Alembic 管理的数据库直接执行升级即可。

| 分类 | 表 |
| --- | --- |
| 组织与权限 | `users`、`refresh_tokens` |
| 基础数据 | `roads`、`devices`、`flight_routes` |
| 巡检业务 | `tasks`、`images`、`detections` |
| 视频识别 | `video_inspection_jobs`、`video_job_frames` |
| 复核评估 | `reviews`、`assessments` |
| 处置 | `work_orders`、`order_events` |
| 系统 | `model_versions`、`sys_params`、`audit_logs` |

### 2.3 数据血缘（一图看懂）

```
roads/devices ──< tasks ──< images ──< detections ──< reviews
                    │                        │
       flight_routes┘(route_id)              ├─> assessments ──> work_orders ──< order_events
                    │                        │                     ▲
        video_inspection_jobs ──< video_job_frames ──> images ──────┘（工单可回指评估与检测）
```

影像上传时按 SHA-256 查重，**同一张图重复上传直接 409**，不会污染检测数据；视频按“任务 + SHA-256”查重。

**全局数据联动**：任务、航线、路段、影像、视频作业、检测、评估、工单互相可达。列表接口支持按 `road_id/route_id/device_id/task_id/job_id/detection_id` 跨表筛选，详情接口批量装配关联对象的真实字段（无关联即返回 `null`，绝不估算），前端每个页面都把这些字段做成可点击的跳转入口。实现方式复用既有列（`flight_routes.waypoints`、`roads.geometry`、`video_job_frames`、`work_orders.assessment_id`），**没有新增表或字段，不需要迁移**。

---

## 三、快速启动（Windows 本机开发）

前置：Python 3.11+、Node 22+、MySQL 8.0 已启动（端口 3306）。

```bat
:: 1) 首次：建库建账号（仅需一次）
mysql -u root -p < deploy\init_db.sql

:: 2) 双击 start.bat —— 自动建虚拟环境、装依赖、开三个窗口
```

启动后：

| 服务 | 地址 |
| --- | --- |
| 前端 | http://127.0.0.1:5173/ |
| 后端 API 文档 | http://127.0.0.1:9000/docs |
| AI 健康检查 | http://127.0.0.1:8000/health |

停止：双击 `stop.bat`。

### 两个入口

| 入口 | 语言 | 说明 |
| --- | --- | --- |
| `start.bat` / `stop.bat` | **英文输出** | 直接双击即可。纯 ASCII 编码，任何 Windows 都不会乱码。 |
| `start-ps.bat` / `stop-ps.bat` | **中文输出** | 双击后转调 `start.ps1` / `stop.ps1`（PowerShell 版）。 |

> **为什么 bat 是英文？** `cmd.exe` 按控制台代码页（中文 Windows 为 GBK/936）解析 bat 文件。
> 中文 bat 若存成 UTF-8，中文行会被解码成乱码，而乱码行会被 cmd 当成命令执行，
> 表现为满屏 `'indstr' 不是内部或外部命令`（`findstr` 被截断成 `indstr`、`exit` 截断成 `xit`）。
> 想要中文就用 PowerShell 版 —— `.ps1` 存为 UTF-8 **带 BOM** 即可正确解码。

### start.bat 会做什么

1. **释放端口**：结束占用 9000 / 8000 / 5173 的进程（带守卫：跳过空 PID、非数字 PID 和 PID ≤ 4，
   避免误杀 System 进程；用 `taskkill /T` 连子进程树一起结束，不留孤儿进程）
2. **检查 MySQL**：自动探测服务名（MySQL / MySQL80 / MySQL90 / MySQL95…），未运行则尝试启动；
   失败只告警不阻断（前端和 AI 服务不依赖数据库）
3. **检查依赖**：`.venv` / `node_modules` 不存在才安装，已存在直接跳过
4. **启动三服务**：各开一个窗口，等待端口就绪后才继续（轮询而非固定 sleep）
5. 打印三个访问地址

> AI 服务优先使用仓库根目录的 `.training-venv\Scripts\python.exe`（本机 CUDA 推理环境），其次使用 `ai-service\.venv\Scripts\python.exe`，最后回退全局 `python`。CPU 环境仍可推理，但速度不保证接近实时。

### 手动启动（等价）

```bash
# 后端
cd backend
python -m venv .venv && .venv/Scripts/pip install -r requirements.txt
.venv/Scripts/python -m uvicorn app.main:app --host 127.0.0.1 --port 9000

# AI 服务（新终端）
cd ai-service
pip install -r requirements.txt
python -m uvicorn app:app --host 127.0.0.1 --port 8000

# 前端（新终端）
cd frontend
npm install && npm run dev
```

---

## 四、账号与角色

### 4.1 初始账号

本机开发环境首次启动自动生成 `admin / Admin@uav123`（首次登录强制改密）。生产环境必须设置 `BOOTSTRAP_ADMIN_PASSWORD`，空库启动时才会创建管理员；推荐运行 `deploy/up.ps1` 自动生成随机口令和其他密钥。

如需启用 5 个角色的一键演示入口（仅限可信本机/内网），必须在未跟踪的 `backend/.env` 中为五个账号分别配置唯一强密码：

```bash
设置 `APP_ENV=dev`、`DEMO_LOGIN_ENABLED=true` 与 `DEMO_*_PASSWORD` 五项，然后运行：

backend/.venv/Scripts/python.exe backend/scripts/reset_demo.py --accounts

登录页的“使用此账号”只填充唯一用户名，密码仍需人工输入；“一键进入”仅在开发/演示环境开关开启时出现，由后端签发真实 JWT。生产环境即使误设开关也不会开放快捷登录。
```

| 角色 | 账号 | 密码 |
| --- | --- | --- |
| 系统管理员 | `demo_admin01` | `DEMO_ADMIN_PASSWORD` |
| 巡检操作员 | `operator01` | `DEMO_OPERATOR_PASSWORD` |
| 复核人员 | `reviewer01` | `DEMO_REVIEWER_PASSWORD` |
| 管养决策人员 | `decision01` | `DEMO_DECISION_PASSWORD` |
| 只读用户 | `viewer01` | `DEMO_VIEWER_PASSWORD` |

> 正式管理员 `admin` 从不参与快捷登录。演示账号只是"账号"，不是业务数据；关闭开关后入口隐藏，已有账号也不会被自动删除。
> 想彻底回到空库：`.venv/Scripts/python.exe scripts/reset_demo.py`（不带 `--accounts`）。

### 4.2 五种角色的职责差异（核心）

| 角色 | 一句话职责 | 专属工作台内容 | 关键权限点 |
| --- | --- | --- | --- |
| **admin** 系统管理员 | 管人、管系统 | 用户数/角色分布、模型版本状态、审计日志、系统参数 | `user:manage` `system:manage` |
| **operator** 巡检操作员 | 把任务跑完 | 我的进行中任务、待上传影像、待触发检测、视频识别 | `task:write` `image:write` `detect:trigger` `base:write` `video:write` |
| **reviewer** 复核人员 | 判定 AI 结果对不对 | 待复核队列、今日已复核量、驳回率、AI 与人工差异 | `review:write` |
| **decision** 管养决策人员 | 拿钱去修并闭环 | 待审评估、待批/待派发/处置中/待验收工单、未闭环任务、报告导出 | `assessment:write` `order:manage` `order:progress` `report:export` |
| **viewer** 只读用户 | 只看不动 | 全局看板、地图、统计图表 | 无写权限（任何写操作后端 403） |

权限点 → 角色映射（`backend/app/core/constants.py`，单一事实来源）：

| 权限点 | admin | operator | reviewer | decision | viewer |
| --- | :-: | :-: | :-: | :-: | :-: |
| `user:manage` | ✅ | | | | |
| `system:manage` | ✅ | | | | |
| `base:write`（路段/设备/航线） | ✅ | ✅ | | | |
| `task:write` | ✅ | ✅ | | | |
| `image:write` | ✅ | ✅ | | | |
| `detect:trigger` | ✅ | ✅ | | | |
| `review:write` | | | ✅ | | |
| `assessment:write` | | | | ✅ | |
| `order:manage`（建/审/关） | | | | ✅ | |
| `order:progress`（进度回填/处置闭环） | ✅ | | | ✅ | |
| `report:export` | | | | ✅ | |
| `ai:report` | ✅ | | ✅ | ✅ | |

**双保险**：前端按权限隐藏按钮只是体验优化，真正的拦截在后端 `require_perm()` 依赖注入，绕过前端直接调接口一律 403。

---

## 五、业务流程

```
创建任务(draft) → start → inspecting → pause(记录断点航点) → resume → completed
                              └── abort(必须填原因)

影像上传 → 触发 AI 检测 → detections(AI 结果)
        → 人工复核(confirm / modify / reject，留 before/after 快照)
        → 技术状况评估(维度加权定级 I~IV，调用真实知识库生成成因与处治建议)
        → 工单(决策人员审批/派发/处置/关闭：approved → dispatched → processing → done → closed，全链路时间线)
        → 任务闭环(关联工单全部关闭或驳回后自动标记「已闭环」)
        → 报告导出(xlsx)
```

巡检操作员只负责巡检作业与视频/影像接入，不参与工单环节；复核人员完成人工复核后，结果与评估流转给管养决策人员，由决策人员编制养护方案并一并执行工单审批、派发、处置完工与关闭。任务不单独维护闭环字段，列表与详情根据关联工单实时计算 `closed_loop / order_count / open_order_count`：存在未关闭（含待验收 `done`）的工单即「未闭环」，全部关闭或驳回自动「已闭环」。

任务状态流转由 `TASK_TRANSITIONS` 状态机约束，非法流转返回 409，并携带当前状态与允许动作。

### 检测类别与等级

| 编号 | 类别 | 归属 |
| --- | --- | --- |
| A01 / A02 / A03 | 落石 / 倒伏树木 / 滑坡堆积 | A 类 道路异物 |
| B01 / B02 / B03 | 积水 / 结冰积雪 / 路面损坏 | B 类 路面状态 |
| B04 / B05 / B06 / B07 | 纵向裂缝 / 横向裂缝 / 网裂 / 坑槽 | B 类 路面状态；当前模型可识别 |
| C01 / C02 | 边坡病害 / 隧道病害 | C 类 结构病害 |

危害等级：I（轻微）/ II（一般）/ III（严重）/ IV（危急）。

---

## 六、AI 服务说明（无模拟）

- 默认使用[增强版视觉模型](docs/视觉增强实测.md)，覆盖纵向裂缝、横向裂缝、网裂、坑槽、积水、隧道衬砌裂缝和路面结冰。可切换到四类航拍模型 `weights/road_damage_4cls_yolov8s_896.onnx`。
- `download_model.py` 下载的是早期开源兜底模型 `weights/uav_its.onnx`（MIT，SHA-256 校验），仅在显式用 `MODEL_PATH` 指定时才生效，不再作为默认权重；来源与适用边界见 [模型来源说明](docs/model-attribution.md)。
- 四类航拍权重依赖切块推理（`TILE_SCALE=0.75`）、植被过滤与裂缝方向/共线后处理来达到当前效果，单独拿 onnx 文件自行解码不会有同等召回。
- 管理员可在模型管理页登记权重指纹，部署后确认与运行中的主模型匹配。图片和视频检测详情保留实际推理的 SHA-256。[训练与验收](docs/detection-coverage.md)
- **无权重时 `/detect` 返回 503**，正文提示"模型未加载"，前端显示同样文案。**不会随机生成任何检测框。**
- 影像管理可为单张 JPEG/TIFF 检测指定置信度阈值，留空时使用模型阈值。病害检测列表支持按类别、置信度区间筛选和排序。
- 后端通过 `httpx` 调用，503 原样透传给前端，不会降级为假数据。
- `/health` 返回 `model_loaded`、`load_error` 与推理设备，便于排错。

### 6.1 真实飞行视频识别

- 入口：菜单“视频识别检测”，或工作台中道路空的真实无人机照片/录像。同一个异步队列既收飞行录像（MP4 / MOV / AVI / MKV），也收巡检图片（JPG / PNG / TIFF），图片按单帧作业处理并同样产出可复核的检测结果。
- 视频默认最大 1024 MB，取值来自系统参数 `video_max_mb`（缺失或越界时回退 `VIDEO_MAX_MB`）；采样间隔 0.5–30 秒，单任务最多采样 900 帧。采样间隔只决定入库的关键帧数量，逐帧识别与画框不受影响。
- 上传接口创建异步任务，前端每 2 秒轮询进度。后端以每批 4 帧调用 ONNX 模型，按类别和运动位置关联跨帧目标，输出带跟踪号的 MP4。阳性关键帧入库后可在视频详情和病害检测结果中查询同一跟踪编号。采样间隔控制关键帧入库，输出视频仍逐帧处理。
- 任务完成后，`GET /api/video-inspections/{id}` 返回 `annotated_video_url`；前端使用登录令牌请求 `GET /api/video-inspections/{id}/annotated-video` 并播放或下载。结果视频保存在私有视频目录，接口要求登录。当前 OpenCV 编码的结果视频不保留原音轨。
- **病害时间轴**：后端把阳性帧按时间合并成病害时段（相邻阳性帧间隔超过 3 个采样周期且不少于 6 秒即断段），每段给出真实起止毫秒、帧号、检出数、类别与等级、复核状态和工单数。点击时段或“打开帧”即把播放器 `currentTime` 定位到该时刻，播放进度反向驱动播放头；结果视频尚未生成时时间轴照常可用，并在完成段上直接定位。
- **时长与帧率只取真实值**：结果视频逐帧写出，与原始视频等长，因此时长取自带框视频自身的元数据，帧率 = 库内 `total_frames / 时长`。元数据未就绪时显示“未知 / 帧率未知”，时间轴退化为“按最后检出时刻展示”，不显示推算倍数或假帧率。
- **上下文与结果去向**：详情页头部展示所属任务、路段、航线（含航点数）、上传人与真实耗时/剩余时间，可一键跳转任务详情与地图航线；“结果去向”按 `review_summary`、`order_count`、`detection_count` 显示计数并深链复核工作台、`/orders?detection_id=` 与 `/detections?job_id=`。检测列表再按 `?job_id=&frame=` 回指具体视频帧。
- 关键帧卡片上的“生成评估”“创建工单”分别要求 `detect:trigger` 与 `order:manage`，工单标题与优先级由真实类别和等级派生；操作后重新拉取任务详情，计数不会自增伪造。
- 页面支持 `?task_id=` 只列该任务作业、`?job_id=` 直达尚未入列表的作业，从任务详情或地图进入时上下文自动带入。
- 原始视频只保存在 `backend/private_uploads/`，没有公开 URL。重复视频按“任务 + SHA-256”返回 409，失败任务可显式重试；进程重启会把中断任务恢复到可重试状态。
- Docker 部署使用独立的 `uav_private_videos` 卷持久化原始视频；nginx 接收上限为 1100 MB，前端上传超时为 30 分钟，以覆盖 1024 MB 业务上限及 multipart 开销。
- 当前没有可用权重（默认 `weights/inspection_7cls.onnx`）时，任务必须如实失败并显示模型未加载，绝不生成假检测框。可运行 `backend\.venv\Scripts\python.exe backend\scripts\smoke_video_model.py` 用上游公开样例验证本地上传和结果落库；脚本会创建一条明确标为“模型联调”的任务记录。
- 2026-11-04 本机联调：公开样例生成的 2 秒 MP4 已完成真实上传、4 帧采样、4 个阳性关键帧和 7 条坑槽检测记录（任务 #1、视频任务 #1）。这仅证明链路可用；用户自己的无人机录像是否检出，取决于画面、采样间隔和模型适配度。
- 2026-11-17 本机 RTX 3050 历史验收（旧版 uav_its 模型）：377 张独立 China Drone 测试图上，固定置信度 0.25、IoU 0.5 的检测 F1 从 0.015 提升到 0.642；该版模型测试集 mAP@0.5 为 0.536。完整后端任务处理 300 帧、30 FPS、640×640 的 10 秒测试视频用时 11.35 秒，生成 300 帧带框视频及 5 张阳性关键帧。此速度只代表该本机环境；用户自己的录像仍需验收，且输出不保留原音轨。

### 6.2 “小路”企业 AI 助手

`小路` 通过后端 `/api/ai/status|chat|report` 代理 OpenAI-compatible 服务。浏览器不保存、也不提交 API Key；生产密钥只允许写入未跟踪的 `backend/.env`：

```dotenv
LLM_ENABLED=false
LLM_BASE_URL=https://api.deepseek.com/v1
LLM_API_KEY=
LLM_MODEL=deepseek-flash
LLM_TIMEOUT_SECONDS=40
```

获得企业密钥后再设置 `LLM_ENABLED=true` 并重启后端。报告只向模型提供有界的结构化元数据（最多 50 条检测、20 条工单），不上传原始视频或图片；对话每分钟 10 次，报告每分钟 3 次。报告权限仅授予管理员、复核人员和决策人员，操作写入审计日志但不记录对话正文或密钥。若使用互联网模型提供商，结构化任务元数据将离开本机，部署方应先完成数据分类、脱敏和供应商合规评估。

### 6.3 航线地图规划（在地图上点航点）

- 入口：基础数据 → 航线 →「在地图上规划航线」或行内「规划航点」；「地图看板」只读展示路段几何、航线航点与有 GPS 的检测点。
- 在路段台账的「路段线形」录入 GeoJSON `LineString`，坐标为 WGS-84 的 `[经度, 纬度]`。规划时关联该路段，空航线可沿线形正向或反向生成航点，再在地图上编辑。生成沿用单条航线 500 个航点的上限。
- 地图看板、航线列表、航点编辑器、大屏空间图与轨迹回放统一使用 Leaflet。底图为 Esri 卫星影像，需能访问其瓦片服务；底图不可达时业务数据仍可按坐标绘制。
- 库内坐标、地图绘制及导出 KML 均使用 WGS-84，点选和拖动不做 GCJ-02 换算。
- 交互：地图上依次单击生成航点，圆点可拖动微调，支持撤销最后一点、清空、上移/下移、删除，以及逐点编辑动作（过渡 / 拍照 / 录像 / 悬停 / 返航）、相对高度、悬停时长和说明。选中路段后可用其几何画出参考线并自动定位。`base:write` 之外的账号只能查看，画布不写入。
- 校验与派生都在服务端（`backend/app/services/geo.py`）：航点数 2–500、经纬度范围、相邻完全重复点拒绝、高度 0–500 m、悬停 0–600 s、航线巡航速度 0–30 m/s，动作必须在白名单内，违规返回 400 与中文原因；里程（haversine 折线累加）、航点数、预计航时（`ceil(里程/速度 + 悬停总时长)`）与逐点累计里程/方位角由服务端回填。前端预览使用同一口径，保存后以服务端回填值为准。
- `PUT /api/routes/{id}` 区分「未提交 waypoints」与「显式空数组」：在台账表单改名称备注不会清空已规划航点，只有航点编辑器提交空列表才清空。
- `GET /api/routes/{id}/kml` 用真实航点导出 KML 供航线软件导入；未规划航点返回 409。系统不向飞控下发任务，KML 只是导出物。
- 复用 `flight_routes.waypoints`、`roads.geometry` 既有 TEXT 列，**未新增表或字段**。

---

## 七、目录结构

```
uav-its-v2/
├─ backend/
│  ├─ app/
│  │  ├─ main.py            FastAPI 入口：建表、seed、异常统一 JSON、业务 router
│  │  ├─ core/              config / constants / security / deps(鉴权)
│  │  ├─ models/            17 张表 ORM
│  │  ├─ schemas/           请求响应模型
│  │  ├─ services/          audit / state_machine / storage / rag / assessment / ai_client / geo / video_annotation
│  │  └─ api/               13 个路由模块
│  ├─ knowledge/            causes.json / specs.json / budget.json（真实知识库）
│  ├─ scripts/              smoke_test.py / flow_test.py / reset_demo.py
│  └─ uploads/              影像文件（按 年月/任务号/uuid 落盘）
├─ ai-service/              ONNX 推理服务（无权重 503）
├─ frontend/                Vue3 前端
├─ deploy/                  init_db.sql + 3 个 Dockerfile + nginx/（HTTP/HTTPS 两套配置与安全头片段）+ 生产上线清单.md + certs/（证书挂载点，内容不入库）
├─ weights/                 ONNX 权重（.gitignore 排除，运行时挂载）
├─ docker-compose.yml       四服务编排
├─ start.bat / stop.bat     Windows 一键启停（英文输出，ASCII + CRLF）
├─ start.ps1 / stop.ps1     同上，中文输出（UTF-8 带 BOM + CRLF）
├─ start-ps.bat / stop-ps.bat   ps1 的双击壳（.ps1 双击不会执行）
└─ README.md
```

### 后端接口一览

| 模块 | 前缀 |
| --- | --- |
| 认证 | `/api/auth`（login / refresh / logout / me / change-password） |
| 用户管理 | `/api/users` |
| 字典 | `/api/meta` |
| 工作台 | `/api/dashboard`（`/todos`、`/stats` 按角色返回不同内容） |
| 基础数据 | `/api/roads`、`/api/devices`、`/api/routes`（航线含航点读写与 `/{id}/kml` 导出） |
| 任务 | `/api/tasks`（含状态机 transition；支持 `road_id/route_id/device_id/mine` 跨表筛选） |
| 影像 | `/api/images` |
| 检测 | `/api/detections`（支持 `job_id/task_id/road_id/route_id/level/review_status/cls`，详情内嵌复核、评估与工单） |
| 复核 | `/api/reviews`（`/queue`、before/after 快照） |
| 评估 | `/api/assessments` |
| 工单 | `/api/orders`（含时间线；支持 `detection_id/task_id/road_id/route_id/overdue/mine`，可回指评估） |
| 系统 | `/api/models`、`/api/params`、`/api/logs` |
| 报告 | `/api/report`（summary + xlsx 导出） |
| 视频识别 | `/api/video-inspections`（上传 / 任务 / 结果 / 重试 / `/{id}/annotated-video` 带框视频；列表支持 `task_id/road_id/route_id/device_id/status`） |
| 小路 AI | `/api/ai`（status / chat / report） |

### 7.1 系统参数真正生效

`sys_params` 的 6 个参数全部接入运行逻辑，定义与消费方集中在 `backend/app/services/params.py`（`PARAM_SPECS`：类型、区间、步长、单位、默认值、生效说明、消费文件）。初始化数据、写入校验、接口台账、业务读取都由它派生，不存在"改了不生效"的参数。

| 参数 | 默认 | 生效位置 |
| --- | --- | --- |
| `conf_threshold` | 0（不覆盖） | 影像/任务/视频推理请求的 conf；为 0 时沿用 ai-service 模型内置逐类阈值，响应体回显并写审计 |
| `iou_threshold` | 0.45 | 推理请求 NMS 阈值，请求显式传参优先 |
| `image_max_mb` | 环境变量回退 | 影像上传大小校验与 413 文案 |
| `video_max_mb` | 环境变量回退 | 视频上传流式大小校验与 413 文案 |
| `level_review_required` | 3 | 该等级及以上且仍待复核的病害不允许建单，返回 409 并说明门槛 |
| `log_retention_months` | 6 | 应用启动与 `POST /api/logs/purge` 删除超期审计日志 |

取值优先级为「请求显式值 > 系统参数 > 规格默认」，每次请求读库，**保存后无需重启**。`PUT /api/params/{key}` 按区间校验，越界返回 400 并给出允许范围；`GET /api/params` 额外返回 `effective_value`、`value_source`（系统参数 / 环境变量回退 / 默认值）、`effect`、`consumers`，管理页 `/system/params` 直接展示"当前生效值 + 来源 + 生效范围"，并把未接入运行逻辑的历史参数标记为只读。上传上限受 nginx `client_max_body_size`（1100 MB）约束，调大业务参数时必须同步调大代理限制。

---

## 八、验收自测

可在仓库根目录运行 `python backend/scripts/check_project.py` 作为合并前门禁。执行机需要
Python 3.11 与两套 Python 服务的依赖、Node.js 22 与前端依赖，以及带 Compose 插件的 Docker CLI。
Python 测试使用临时 SQLite 和无权重的 AI 测试环境，Compose 校验只解析配置。
Gitee Go 的仓库构建步骤可以调用同一个入口。若执行机已拉取目标分支，传入 `--base <合并基准提交>` 可检查整个提交差异的空白问题。
`smoke_test.py` 和 `flow_test.py` 会创建业务数据，应在独立预发库执行。

```sh
python -m pip install -r backend/requirements.txt -r ai-service/requirements.txt
npm --prefix frontend ci
python backend/scripts/check_project.py
```

```bash
cd backend
.venv/Scripts/python.exe scripts/smoke_test.py   # 接口冒烟：登录/JWT/RBAC/CRUD
.venv/Scripts/python.exe scripts/flow_test.py    # 全链路：任务→影像→检测→复核→评估→工单→报告

# 单元与接口测试（本机基线环境无 pymysql，用 SQLite 运行）
DATABASE_URL="sqlite:///./test.sqlite" .venv/Scripts/python.exe -m pytest tests -q   # 179 项通过

# AI 服务测试（12 项通过、1 项跳过）
cd ../ai-service && python -m pytest tests -q

# 前端测试（20 个文件 99 项通过）与构建
cd ../frontend && npx vitest run && npm run build
```

已验证通过项：Alembic 空库建表与版本升级、登录与 refresh、RBAC 越权 403、
无 token 401、任务状态机（含非法流转 409、允许动作列表与中止必填原因）、
工单并发状态变更防重复、影像上传与 SHA-256 查重 409、
无权重检测 503、复核留痕、评估调用真实知识库、工单全链路时间线、报告导出、
航点校验与派生里程/航时回填、病害时段聚合与跨页深链、
业务列表分页信封（`items/total/page/page_size/pages`，未传分页参数时保持旧数组响应）、
系统参数逐项生效（推理阈值随请求下发并回显、上传上限与 413 文案、3 级待复核病害建单 409、
审计日志按保留期清理、越界写入 400）、
前端 `vite build` 通过、全量 grep 无 mock/random/simulate 残留。

---

## 九、Docker 部署（生产 / 整体演示）

Windows 首次部署运行 `powershell -ExecutionPolicy Bypass -File deploy/up.ps1`，脚本在仓库根目录生成未跟踪的 `.env`，显示一次初始管理员口令，然后校验配置并执行 `docker compose up -d --build`。已有 `.env` 时可直接运行 `docker compose up -d --build`；缺少数据库或 JWT 密钥会在配置阶段报错。

| 服务 | 端口 |
| --- | --- |
| frontend (nginx) | 80 / 443（可用 `.env` 的 `HTTP_PORT` / `HTTPS_PORT` 改映射） |
| backend | 仅容器内 9000 |
| ai-service | 仅容器内 8000 |
| video-worker | 无监听端口，后台消费视频任务表 |
| mysql | 仅容器内 3306 |

Compose 默认采用独立 `video-worker`，后端仍将上传任务写入 MySQL，并与 worker 共用媒体卷。
API 重启后，worker 继续处理进行中的任务。worker 会回收超过 `VIDEO_WORKER_TIMEOUT_SECONDS`
（默认 300 秒）没有更新的处理中任务，标为失败，操作员可从详情页走原有重试流程。
已关联人工复核、评估或工单的结果受原有重试规则保护。模型未就绪时，队列保持等待。
本机 `start.bat` 保留进程内模式。Compose 如需回切，先停止 `video-worker`，再将
`VIDEO_WORKER_EXTERNAL=false` 写入 Compose 的 `.env` 并重建后端容器。

`/api/health/live` 检查进程，`/api/health/ready` 检查数据库，管理员可通过
`/api/health/dependencies` 查看 Redis、AI 模型及视频队列。AI 服务单独提供 `/health/ready`，
权重未加载时返回 503。使用 `docker compose logs backend video-worker ai-service` 查看日志，
HTTP 与 AI 调用可按 `request_id` 关联，视频任务可按 `job_id` 查排队时间和处理耗时。

**HTTPS 开关就是证书本身**：把 `fullchain.pem` 与 `privkey.pem` 放进 `deploy/certs/`（该目录内容不入版本库），前端容器启动时自动改用 TLS 模式，80 端口只跳转并保留证书校验路径；目录里没有证书就退回明文 HTTP 模式，仅供内网与整体演示。两种模式共用同一份路由与安全头片段（`deploy/nginx/`），不会行为漂移。

访问 `https://<服务器>/`（有证书）或 `http://<服务器>/`（无证书）。
完整上线步骤、证书签发与续期、备份与验收命令见 [生产上线清单](deploy/生产上线清单.md)。
注意：三个 Dockerfile 的构建上下文都是**仓库根目录**，不要单独拷贝到子目录使用。
权重通过 `./weights:/app/weights` 挂载，不进镜像。

---

## 十、生产交付边界

1. 生产配置校验强制要求至少 32 字符的 JWT 密钥与非开发数据库口令；空库必须提供至少 16 位且含字母、数字的管理员初始口令。
2. 容器只向公网暴露 nginx 80/443；MySQL、后端和 AI 推理服务只在容器网络访问，nginx 不对外代理 AI 原始接口。
3. nginx 已内置 TLS（证书存在即启用）、安全响应头（`nosniff` / `SAMEORIGIN` / `Referrer-Policy` / `Permissions-Policy`）、按客户端 IP 的登录与接口限流、隐藏路径拒绝和 429 语义；`Content-Security-Policy` 与 HSTS 默认注释，需按 [生产上线清单](deploy/生产上线清单.md) 第 3、4 节在真实浏览器验证后再开启。仍由部署方负责的是：有效证书与续期、访问控制（账号只发只读或最小权限）、备份与恢复演练、监控告警。表结构由 Alembic 管理：生产容器启动前自动执行 `alembic upgrade head`，结构变更须新增迁移脚本并先在备份库演练。
4. 模型七类检测的逐类召回率尚未达到需求验收线，检测结果必须人工复核；卫星底图需要部署环境可访问 Esri 瓦片服务。

崔航 A-R1 至 A-R6 的实现、测试和剩余限制见 [平台与业务流程交付记录](docs/cui-platform-delivery.md)。
