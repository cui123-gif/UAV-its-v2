# UAV-ITS v2 · 无人机交通设施巡检系统（正式版）

> 依据《无人机巡检交通设施巡检系统-软件需求规格说明书》重构的生产可用版本。
> 业务库不写入任何模拟检测结果：所有业务数据必须由真实录入或真实 AI 推理产生。首页飞行态势仅用于界面演示，并明确标注“场景演示 · 非实时飞控数据”。

| 项 | 值 |
| --- | --- |
| 前端 | Vue 3 + Vite 5 + Element Plus + Pinia + ECharts + Leaflet |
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

数据库 `images` 表对应字段：`file_path`（相对路径）、`sha256`、`size_bytes`、`width/height`、`shoot_time`、`gps_lon/gps_lat`。
访问时后端把 `/uploads` 挂载为静态目录，前端直接按 `file_path` 拼 URL。

### 2.2 需要什么数据库

**MySQL 8.0 及以上**（用到窗口函数与 `utf8mb4_0900_ai_ci` 排序规则）。

首次使用，用 root 执行一次即可（建库 + 建专用账号，**不要**让应用用 root 连库）：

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

**17 张表不需要手工建** —— 后端启动时 `Base.metadata.create_all` 自动创建。
（生产环境长期演进建议改用 Alembic 做版本化迁移，代码已按可迁移方式组织。）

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
                                             │
                                             └─> assessments ──> work_orders ──< order_events
```

影像上传时按 SHA-256 查重，**同一张图重复上传直接 409**，不会污染检测数据。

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

> AI 服务优先用 `ai-service\.venv\Scripts\python.exe`，没有才回退全局 `python`。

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

首次启动后端自动生成唯一账号 `admin / Admin@uav123`（首次登录强制改密）。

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
| **operator** 巡检操作员 | 把任务跑完 | 我的进行中任务、待上传影像、待触发检测、待回填工单进度 | `task:write` `image:write` `detect:trigger` `base:write` `order:progress` |
| **reviewer** 复核人员 | 判定 AI 结果对不对 | 待复核队列、今日已复核量、驳回率、AI 与人工差异 | `review:write` |
| **decision** 管养决策人员 | 拿钱去修 | 待审评估、待批工单、在办工单、本月资金占用、报告导出 | `assessment:write` `order:manage` `report:export` |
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
| `order:progress`（进度回填） | ✅ | ✅ | | | |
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
        → 工单(approved → dispatched → processing → done → closed，全链路时间线)
        → 报告导出(xlsx)
```

任务状态流转由 `TASK_TRANSITIONS` 状态机约束，非法流转直接 422。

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

- **仓库已内置自训练 4 类模型**：`weights/road_damage_4cls_yolov8s_896.onnx`（YOLOv8s + P2 小目标头，896 输入，42 MB），clone 后无需额外下载即可推理；`ai-service/app.py` 的默认 `MODEL_PATH` 就指向它。
- `download_model.py` 下载的是早期开源兜底模型 `weights/uav_its.onnx`（MIT，SHA-256 校验），仅在显式用 `MODEL_PATH` 指定时才生效，不再作为默认权重；来源与适用边界见 [模型来源说明](docs/model-attribution.md)。
- 自训练权重依赖切块推理（`TILE_SCALE=0.75`）、植被过滤与裂缝方向/共线后处理来达到当前效果，单独拿 onnx 文件自行解码不会有同等召回。
- **无权重时 `/detect` 返回 503**，正文提示"模型未加载"，前端显示同样文案。**不会随机生成任何检测框。**
- 后端通过 `httpx` 调用，503 原样透传给前端，不会降级为假数据。
- `/health` 返回 `model_loaded` 与 `load_error`，便于排错。

### 6.1 真实飞行视频识别

- 入口：工作台中道路上空的真实无人机照片，或菜单“视频识别检测”。
- 支持 MP4 / MOV / AVI，默认最大 1024 MB；采样间隔 0.5–30 秒，单任务最多采样 900 帧。
- 上传接口立即返回异步任务；前端每 2 秒轮询进度。后端单工作线程逐帧调用现有视觉模型，只有检出病害的关键帧才写入 `images`、`detections` 与视频帧关联表。
- 原始视频只保存在 `backend/private_uploads/`，没有公开 URL。重复视频按“任务 + SHA-256”返回 409，失败任务可显式重试；进程重启会把中断任务恢复到可重试状态。
- Docker 部署使用独立的 `uav_private_videos` 卷持久化原始视频；nginx 接收上限为 1100 MB，前端上传超时为 30 分钟，以覆盖 1024 MB 业务上限及 multipart 开销。
- 当前没有可用权重（默认 `weights/road_damage_4cls_yolov8s_896.onnx`）时，任务必须如实失败并显示模型未加载，绝不生成假检测框。可运行 `backend\.venv\Scripts\python.exe backend\scripts\smoke_video_model.py` 用上游公开样例验证本地上传和结果落库；脚本会创建一条明确标为“模型联调”的任务记录。
- 2026-11-04 本机联调：公开样例生成的 2 秒 MP4 已完成真实上传、4 帧采样、4 个阳性关键帧和 7 条坑槽检测记录（任务 #1、视频任务 #1）。这仅证明链路可用；用户自己的无人机录像是否检出，取决于画面、采样间隔和模型适配度。

### 6.2 “小路”企业 AI 助手

`小路` 通过后端 `/api/ai/status|chat|report` 代理 OpenAI-compatible 服务。浏览器不保存、也不提交 API Key；生产密钥只允许写入未跟踪的 `backend/.env`：

```dotenv
LLM_ENABLED=false
LLM_BASE_URL=https://api.deepseek.com/v1
LLM_API_KEY=
LLM_MODEL=deepseek-chat
LLM_TIMEOUT_SECONDS=40
```

获得企业密钥后再设置 `LLM_ENABLED=true` 并重启后端。报告只向模型提供有界的结构化元数据（最多 50 条检测、20 条工单），不上传原始视频或图片；对话每分钟 10 次，报告每分钟 3 次。报告权限仅授予管理员、复核人员和决策人员，操作写入审计日志但不记录对话正文或密钥。若使用互联网模型提供商，结构化任务元数据将离开本机，部署方应先完成数据分类、脱敏和供应商合规评估。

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
│  │  ├─ services/          audit / state_machine / storage / rag / assessment / ai_client
│  │  └─ api/               13 个路由模块
│  ├─ knowledge/            causes.json / specs.json / budget.json（真实知识库）
│  ├─ scripts/              smoke_test.py / flow_test.py / reset_demo.py
│  └─ uploads/              影像文件（按 年月/任务号/uuid 落盘）
├─ ai-service/              ONNX 推理服务（无权重 503）
├─ frontend/                Vue3 前端
├─ deploy/                  init_db.sql + 3 个 Dockerfile + nginx.conf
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
| 基础数据 | `/api/roads`、`/api/devices`、`/api/routes` |
| 任务 | `/api/tasks`（含状态机 transition） |
| 影像 | `/api/images` |
| 检测 | `/api/detections` |
| 复核 | `/api/reviews`（`/queue`、before/after 快照） |
| 评估 | `/api/assessments` |
| 工单 | `/api/orders`（含时间线） |
| 系统 | `/api/models`、`/api/params`、`/api/logs` |
| 报告 | `/api/report`（summary + xlsx 导出） |
| 视频识别 | `/api/video-inspections`（上传 / 任务 / 结果 / 重试） |
| 小路 AI | `/api/ai`（status / chat / report） |

---

## 八、验收自测

```bash
cd backend
.venv/Scripts/python.exe scripts/smoke_test.py   # 接口冒烟：登录/JWT/RBAC/CRUD
.venv/Scripts/python.exe scripts/flow_test.py    # 全链路：任务→影像→检测→复核→评估→工单→报告
```

已验证通过项：17 张表自动创建、登录与 refresh、RBAC 越权 403、无 token 401、
任务状态机（含非法流转 422 / 中止必填原因）、影像上传与 SHA-256 查重 409、
无权重检测 503、复核留痕、评估调用真实知识库、工单全链路时间线、报告导出、
前端 `vite build` 通过、全量 grep 无 mock/random/simulate 残留。

---

## 九、Docker 部署（生产 / 整体演示）

```bash
docker compose up -d --build
```

| 服务 | 端口 |
| --- | --- |
| frontend (nginx) | 8080 |
| backend | 9000 |
| ai-service | 8000 |
| mysql | 3306 |

访问 http://localhost:8080/ 。
注意：三个 Dockerfile 的构建上下文都是**仓库根目录**，不要单独拷贝到子目录使用。
权重通过 `./weights:/app/weights` 挂载，不进镜像。

---

## 十、上线前必改

1. `.env` 中的 `JWT_SECRET` 换成足够长的随机串（现为开发默认值）。
2. MySQL 账号密码换成强口令，禁用 root 远程登录。
3. 后端 `--host` 改为内网地址，前面挂 nginx 做 HTTPS 与限流。
4. `uploads/` 定期备份，并纳入磁盘容量监控。
5. 表结构演进切到 Alembic（当前开发期用 `create_all`）。
