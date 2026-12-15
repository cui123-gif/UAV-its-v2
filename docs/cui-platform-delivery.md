# 崔航分工与平台业务流程交付记录

## 一 分工判定

《无人机巡检系统-三人分工与工作量说明》第 3 章明确将崔航列为成员 A，主责后端平台、业务流程及七个管理页面。验收主线为：管理员登录 → 用户分配角色 → 建立巡检任务并绑定航线 → 基于检测结果创建工单 → 审批、派发、执行、关闭 → 看板回显。病害模型训练、图片/视频检测链路属于成员 C；前端业务页面和 AI 推理服务属于成员 B。A 仍需确保它们经同一权限、任务和工单契约接入。

| 编号 | 文档验收要求 | 当前实现与证据 | 状态 |
| --- | --- | --- | --- |
| A-R1 | 五角色、十三权限点；前端按钮和后端 403；越权不泄露数据 | `core/constants.py` 统一角色权限；测试逐一检查 5×13 权限组合及所有业务路由的认证依赖；路由每次进入受保护页面均刷新当前角色；上传影像改为五分钟的路径签名 URL；用户变更校验合法角色/状态，禁止停用或删除最后一个启用管理员 | 自动权限矩阵和用户管理边界测试通过；真实浏览器用五角色逐一登录走查通过（见第三节） |
| A-R2 | 任务状态机非法转移 409，带允许动作 | 转移表集中在 `TASK_TRANSITIONS`；单入口加行锁，非法请求返回 `current_status`、`allowed_actions`；完成后进度固定 100 | 通过隔离 API 测试；真实浏览器完成任务创建→开始→完成 |
| A-R3 | 工单须关联检测；审批至关闭有执行人/时间；重复请求不重复事件 | 创建时校验检测/评估关联；动作接口加行锁并返回 409；状态变更与 `OrderEvent` 同事务；无效接收人与负费用被拒 | 核心行为通过测试；真实浏览器走完创建→审批→派发→处理→完工→关闭六段事件链；既有数据库字段仍允许历史空关联 |
| A-R4 | 航点、里程、预计航时、KML | 真实航点按 WGS-84 校验并算测地距离，越界/单点拒绝；速度变化时同步更新数据库预计航时；KML 从已存航点生成 | 通过路线 API 测试 |
| A-R5 | 空库建表、管理员登录、完整服务启动 | Alembic 版本化迁移（`backend/alembic`，基线含全部 17 张表），生产容器启动前强制 `alembic upgrade head`；空 SQLite 测试覆盖建表、管理员初始化、登录、首个任务；生产配置强制独立口令，Docker Compose 配置校验通过；`deploy/up.ps1` 生成密钥并启动四服务 | 空库链路与迁移通过隔离测试；生产容器端到端仍未在本机执行（Docker 守护进程不可用） |
| A-R6 | 登录、用户、参数、模型、审计、道路、设备七页 | 七页已经存在，角色路由守卫与后端当前角色同步；用户停用后后端立即拒绝；列表/表单沿用现有接口并接入统一分页；参数页的 6 项 `sys_params` 全部接入运行决策（推理阈值、上传上限、建单复核门槛、审计日志保留期），台账显示生效范围、当前生效值与来源 | 构建与前端测试通过；真实浏览器以五角色逐页验收通过（见第三节），参数逐项生效另有专项复核 |

## 二 关键设计决定

1. **权限以服务器的当前用户记录为准。** 角色调整或停用后，后端每次请求从数据库读取账号状态；前端每次进入受保护路由刷新 `/auth/me` 与权限列表。刷新令牌通过带 `revoked=false` 条件的单条数据库更新抢占，同一令牌并发使用只有一次成功。此选择符合 [OWASP 会话管理建议](https://cheatsheetseries.owasp.org/cheatsheets/Session_Management_Cheat_Sheet.html)对随机会话令牌、服务器存储散列值和轮换的指导。
2. **状态机返回可操作错误。** 409 表示与当前状态冲突，`allowed_actions` 供页面提示与自动化测试复用。任务与工单在数据库事务内锁定状态行；工单事件与状态一起提交，避免两个审批请求都成功。SQLAlchemy 文档也指出会话内的 ORM 对象可能变旧，需要数据库层的并发控制，见[版本和并发控制说明](https://docs.sqlalchemy.org/en/21/orm/versioning.html)。
3. **图片不再公开静态托管。** 浏览器 `<img>` 标签无法附带现有 Bearer 头，故使用短时 HMAC 签名 URL。签名绑定相对路径和过期时间，服务器验证数据库记录及最终磁盘路径；原始视频继续用受认证的专用接口返回。该机制限制链接泄露后的有效范围，但仍应在生产环境使用 HTTPS 和限制代理日志。
4. **生产启动必须显式配置密钥。** `deploy/up.ps1` 首次生成 `.env` 与初始管理员口令。Compose 不向宿主机暴露数据库、后端和 AI 服务端口；nginx 只代理 `/api` 和签名影像。初始管理员首次登录需改密。
5. **系统参数是可执行的运行配置，不是页面装饰。** `services/params.py` 的 `PARAM_SPECS` 同时定义类型、区间、步长、单位、默认值、生效说明与消费文件，初始化数据、写入校验、管理页台账和业务读取都由它派生，避免"参数存在但无人读取"。取值优先级为「请求显式值 > 系统参数 > 规格默认」，且每项在请求内实时读库，保存后无需重启。缺失或越界的库值返回 `None`，调用方回退环境变量，绝不用默认值掩盖配置错误。`conf_threshold` 默认 0 表示不覆盖 ai-service 的逐类阈值（服务端只要收到非空 `conf` 就会整体替换逐类阈值表）。
6. **高危病害建单门槛由参数裁决。** 创建工单时在事务内读取 `level_review_required`，等级达到门槛且 `review_status=pending` 的检测记录返回 409，`detail` 携带 `threshold`、`level`、`review_status` 供前端提示与自动化测试复用。该校验放在检测关联解析路径上，因此显式指定评估或仅指定检测都同规则拦截。
7. **公网暴露面收在 nginx 一处，且开关是证书而不是配置项。** `deploy/nginx/` 拆成 `nginx-http.conf` / `nginx-tls.conf` 两套 server 块，共用 `app-common.conf`（路由与代理）与 `security-headers.conf`（安全头），前端容器按 `deploy/certs/` 下是否同时存在 `fullchain.pem` + `privkey.pem` 选用哪套，避免"改了 .env 忘了改 nginx"导致内网演示与公网行为不一致。证书目录内容与私钥由 `.gitignore` 排除，只保留说明文件入库。限流按客户端 IP 放在 nginx（登录与刷新 6 次/分钟、其余 API 40 次/秒、每 IP 40 并发、超限 429），与后端"按账号 5 次失败锁 10 分钟"互补：后者是进程内计数、重启清零，且可被用来锁死已知用户名。CSP 与 HSTS 一律默认注释——前者会让地图与图表静默失效，后者下发后浏览器不可回退，两者都必须在真实浏览器验证后由部署方开启。

## 三 验收方式

后端测试使用独立 SQLite，不写入现有 MySQL：`cd backend && .venv/Scripts/python.exe -m pytest -q`。前端测试和构建：`cd frontend && npm test -- --run && npm run build`。部署配置：设置强随机 `MYSQL_ROOT_PASSWORD`、`MYSQL_PASSWORD`、`JWT_SECRET` 后运行 `docker compose config --quiet`。在 Windows 可用 PowerShell Parser 静态检查 `start.ps1`、`stop.ps1` 和 `deploy/up.ps1`。

本轮执行结果：后端 **179 passed**（含分页契约、5×13 权限矩阵与 33 项系统参数生效回归）；AI 服务 **12 passed、1 skipped**（批量检测测试显式固定四类模拟输出，避免已加载七类生产模型影响模拟形状）；前端 **20 个文件 99 passed**；Vite 生产构建、Compose 配置、三个 PowerShell 脚本语法和 `git diff --check` 均通过。本机 `/api/health`、AI `/health` 和前端登录页返回 200，AI 已加载七类 ONNX 权重（模型页显示真实权重路径及“尚缺训练覆盖”十类清单）。

真实浏览器验收（本机 :5173 / :9000 / :8000 同时运行）结果：

- **admin**：用户管理 6 个账号并按角色筛选；参数页 6 项参数均显示"当前生效值 + 来源 + 生效范围 + 消费方"；审计日志 67 条、4 页，翻页正常；道路页通过界面新建 `G320-KM12`；设备页新建 `UAV-07`；模型页显示“AI 推理服务在线，模型已加载”；新建任务 `T20261126001` 并开始、完成；导航 17 项。
- **operator**：无“新建工单”入口；对派发工单执行“开始处理→完工”。
- **reviewer**：复核队列 21 条，提交“确认”后降为 20 条并提示“复核已提交并留痕”；直访 `/system/users` 被重定向 `/403`。
- **decision**：仅该角色可见“新建工单”；创建 `WO20261126001` 必须绑定检测 #8，依次执行审批→派发→关闭；时间线完整呈现创建/审批/派发/处理/完工/关闭 6 条事件及操作人、时间。
- **viewer**：工作台、任务、工单均为只读（无新建/推进按钮）；`/roads` 与 `/system/params` 路由守卫返回 403；携带真实 token 调用 `/api/users` 返回 403“当前角色（viewer）无此操作权限”。
- 审计日志按时间倒序记录上述全部动作：`road:create`、`device:create`、`task:*`、`order:*`、`review:confirm`、`param:update`（含改前改后值）、`log:purge`（含删除数与截断点）与五角色 `demo_login`。

系统参数生效专项复核（本机 :5173 / :9000 / :8000，验证后未留下业务数据）：

- `/system/params` 台账按 `PARAM_SPECS` 展示 6 项可执行参数的“当前生效值 + 来源 + 生效范围 + 消费方”；库中若存在未接入运行逻辑的历史参数，接口以 `value_source=未接入运行逻辑（只读登记）` 返回，`PUT` 该键返回 400（本机库当前只有这 6 项，该分支由后端与前端测试覆盖）。界面上把 `iou_threshold` 由 0.45 改为 0.5 再改回 0.45，保存后 `GET /api/params` 的 `effective_value` 立即同步，无需重启。
- 写入越界被拒：`PUT /api/params/level_review_required` 提交 `5` 返回 400 并给出允许区间；`PUT /api/params/unknown_key` 返回 404。
- 建单门槛真实拦截：以 `decision01` 对检测 #8（3 级、待复核）建单返回 409，前端 toast 显示“3 级病害需先完成人工复核才能建单（系统参数 level_review_required=3）”，工单列表条数不变；把门槛临时调到 4 后同一请求放行，生成 `WO20261126002`，随即用 `DELETE /api/orders/{id}` 删除并把门槛恢复为 3，工单列表回到验证前状态。`order:manage` 只授予决策角色，管理员同样被 403 拒绝。
- 上传上限：影像与视频上传的大小校验与 413 文案取自 `image_max_mb`/`video_max_mb`；库值缺失时回退环境变量，隔离测试分别覆盖“参数生效”与“回退环境变量”两条路径。
- 审计日志保留期：`POST /api/logs/purge` 返回 `{deleted, months, cutoff}`，本次为 `{deleted: 0, months: 6, cutoff: '2026-05-01 00:00:00'}`；截断点取“当前月往前 N 个月的首日零点”，`created_at` 为空的记录不删除。应用启动时执行同一清理。

现场演示可按分工文档第 3.6 节顺序执行：用管理员建五角色用户；只读用户直接调用管理接口确认 403；任务从待执行推进到完成再非法启动确认 409 与空允许动作；从真实检测记录建单并走完审批；改变账号角色后重新导航确认菜单变化。检测样例必须注明七类模型当前精度未达需求验收线。

部署加固专项验证（本机 Docker + 真实 nginx 容器，非纸面推演）：

- 两套配置分别 `nginx -t` 通过（HTTP 模式与放入临时自签证书的 HTTPS 模式）。
- HTTPS 模式实测：80 端口 `/dashboard` 返回 301 且 `Location: https://…`；443 返回 200 并带 `X-Content-Type-Options: nosniff`、`X-Frame-Options: SAMEORIGIN`、`Referrer-Policy: strict-origin-when-cross-origin`、`Permissions-Policy` 禁用摄像头/麦克风/定位，`Server: nginx` 不带版本号；`/healthz` 返回 `ok`；`/.env` 返回 403；`/uploads/...` 响应含 `Cache-Control: private, no-store`（验证了"子块自带 add_header 会丢弃父块安全头"这一 nginx 继承陷阱已通过逐 location include 规避）。
- 协议下限实测：`openssl s_client -tls1 / -tls1_1` 握手被拒，`-tls1_2 / -tls1_3` 正常协商。
- 限流实测：连续 12 次 `POST /api/auth/login`（上游故意不可达）前 6 次透传为 502、第 7 次起返回 429，HTTP 与 HTTPS 两种模式行为一致。
- 容器启动判断实测：证书目录有 `fullchain.pem` + `privkey.pem` 时选用 TLS 模式，只有说明文件时选用 HTTP 模式；`docker compose config` 渲染出 80/443 发布与 `deploy/certs` 只读挂载，退出码 0。

全栈 Compose 实机验收（2026-11-26，本机 `docker compose up -d --build` 真实起四服务，非隔离容器推演）：

- 三镜像构建成功：backend 658 MB、ai-service 248 MB、frontend（vite 产物 + nginx）。`deploy/certs/` 只有说明文件时容器选用 HTTP 模式（运行配置里 `listen 443` 计数为 0）。
- 容器状态：mysql `Up (healthy)`，backend / ai-service / frontend 全部 `Up`。只有 frontend 向宿主发布 8080/8443（`.env` 设 `HTTP_PORT=8080` 以避开 Windows `http.sys` 占用 80），9000 / 8000 / 3306 均只在容器网络。
- Alembic 在空数据卷上建出 18 张表（17 张业务表 + `alembic_version`），`users` 仅 1 行 admin，无模拟业务数据。
- 经 nginx 的对外行为：`GET /` 200 且带 `X-Content-Type-Options: nosniff`、`X-Frame-Options: SAMEORIGIN`、`Referrer-Policy: strict-origin-when-cross-origin`、`Permissions-Policy` 禁用摄像头/麦克风/定位，`Server: nginx` 无版本号；`GET /` 与 `GET /index.html` 均 `Cache-Control: no-store`；`/assets/index-*.js` 200 且 `public, immutable`；`GET /.git/config` 403；`/healthz` 返回 `ok`；`GET /api/health` 200 且 `capabilities.demo_login=false`。
- 鉴权链路：`GET /api/users` 无 token 401；`POST /api/auth/login` 用 `.env` 里的初始口令返回 200 并签发 236 字符 access token；随后所有业务接口返回 403 `请先修改初始密码` —— 首登强制改密这道闸在真实环境生效，改密前任何数据接口都拿不到。
- 限流：`POST /api/auth/login` 12 连发为 6 次 422 + 6 次 429；`/api/` 档 80 并发 600 请求返回 533 次 429、49 次放行，nginx error.log 记录 `limiting requests, excess: 61.0 by zone "uav_api"`，冷却后恢复 200/401。压测后四容器无一重启。
- AI 服务健康（容器网络内）：`model_loaded=true`、权重 10.7 MB、`sha256=23b9f040…`、输出形状 `[1,11,5376]`。
- 首次 `up -d --build` 连续失败的真实原因已定位，且不是 Dockerfile：VM `init.log` 出现三次内核启动，宿主机 15.8 GB 物理内存仅剩 1.2 GB、Commit 29.0/29.4 GB 顶格，8 GB 的 Docker VM 被反复压垮，buildkitd 连接随之 `EOF`（此前镜像层 `short read: unexpected EOF` 同源）。排查同时暴露并修掉两个真实缺陷：仓库缺 `.dockerignore`，构建上下文高达 3.0 GB（含 `training_data`、`.venv`、`node_modules`、`private_uploads`，且会把 `.env` 与证书目录送进上下文），补文件后降到 2.2 MB；ai-service 的 `apt-get` 因 `deb.debian.org` 被本机代理替换成 640 字节假包而以 100 退出，改走清华源。

## 四 尚需外部条件与工程余项

- 七类 ONNX 模型均未达到需求中的召回阈值，另有十类缺少合格标注；不能据此宣称病害检测精准达标。逐类数字见 `detection-coverage.md`。这是成员 C 的模型验收，A 只能保证真实检测记录进入工单流程。
- 腾讯地图 Key 尚未提供，地图底图不能进行真实在线联调。
- 生产容器端到端启动已在本机跑通（见上一节全栈验收），仍未覆盖的是只有公网环境才具备的条件：受信任 CA 证书与续期、域名解析、CDN/SLB 后面的 `set_real_ip_from` 回填、HTTPS 模式下的浏览器逐页验证。这些必须在目标服务器按 [生产上线清单](../deploy/生产上线清单.md) 第 1、3、4、6 节执行。Alembic 基线已覆盖现有 17 张表；后续结构变更须新增迁移并先在备份库演练。
- 本机部署对宿主机内存敏感：Docker Desktop 的 WSL2 VM 在物理内存仅剩 1.2 GB、Commit 顶格时会被反复重启，表现为构建与拉取阶段的 `EOF`。同一套镜像在内存余量正常的服务器上无此问题，但本机复现需先释放内存并把 VM 上限从 8 GB 降到 4 GB。
- 分页采用 `page/page_size` 偏移分页并保留旧数组响应；超大数据量（十万级以上）仍需评估游标分页与索引优化。
- 系统参数已全部接入运行决策（推理阈值、上传上限、复核门槛、日志保留期），但两处仍需部署方确认：一是上传上限同时受 nginx `client_max_body_size`（当前 1100 MB）约束，调大 `video_max_mb` 必须同步改代理；二是本机 `sys_params` 的 `conf_threshold` 已从历史遗留的 0.35 归一为 0（即沿用模型内置逐类阈值），以保持此前已验证的推理行为，若验收要求固定阈值需显式设置。视频文件本身仍无按保留期或配额自动清理的逻辑。

## 五 接口契约速查

| 场景 | 契约 |
| --- | --- |
| 分页列表 | 传 `page`（≥1）和 `page_size`（1–100）返回 `{items,total,page,page_size,pages}`；不传则保持旧数组响应，兼容既有页面与脚本 |
| 非法分页参数 | `page=0`、`page_size=101`、非数字返回 422 |
| 状态冲突 | 任务/工单非法流转返回 409，响应含 `current_status` 与 `allowed_actions` |
| 越权 | 无权限调用返回 403 `{detail,code,ok}`；未携带或过期 token 返回 401 |
| 影像访问 | 上传接口写入磁盘并返回记录；`<img>` 使用短时 HMAC 签名 URL，过期或篡改即拒绝 |
| 审计 | 任务、工单、复核、登录、基础数据写操作均写入 `audit_logs`，保留期由参数 `log_retention_months` 控制 |
| 参数台账 | `GET /api/params` 按 `PARAM_SPECS` 返回每项的 `param_key/param_value/effective_value/value_source/effect/consumers/unit/min/max/step/updated_at`；库值缺失或非法时 `value_source` 显示环境变量回退或默认值 |
| 参数写入 | `PUT /api/params/{key}` 按类型与区间校验，越界返回 400 并给出允许范围与单位；库中不存在的键返回 404，存在但未接入 `PARAM_SPECS` 的键返回 400“未接入运行逻辑，不允许配置”；成功后立即生效，不需重启服务 |
| 推理阈值 | 影像/任务/视频推理请求的 `conf`、`iou` 遵循「请求显式值 > 系统参数 > 规格默认」，`conf=0` 表示不覆盖 ai-service 的逐类阈值；响应回显实际下发值并写入审计明细 |
| 上传上限 | 超过 `image_max_mb`/`video_max_mb` 返回 413，文案中的上限取自当前生效值而非硬编码 |
| 建单门槛 | 等级 ≥ `level_review_required` 且 `review_status=pending` 的检测记录建单返回 409 `{message,threshold,level,review_status}`；复核完成或门槛调低后即放行 |
| 日志清理 | `POST /api/logs/purge`（`system:manage`）返回 `{deleted,months,cutoff}`，`cutoff` 为当月往前 `log_retention_months` 个月的首日零点；`created_at` 为空的记录不删除。应用启动时执行同一清理 |
| 对外暴露面 | 只有 nginx 向宿主机发布 80/443（`.env` 可改端口映射）；`deploy/certs/` 有证书即 HTTPS 模式，80 端口只 301 跳转并保留 ACME 校验路径，无证书退回 HTTP 模式；nginx 不代理 AI 原始接口，隐藏路径 403，登录与刷新按 IP 限流 6 次/分钟、其余 API 40 次/秒，超限 429 |

## 六 2026-11-29 回归与部署验收

- 后端 186 项、AI 服务 21 项、前端 99 项测试通过。AI 全量测试临时补齐训练数据预处理所需的 Pillow。干净容器构建与 Compose 配置校验通过。
- 独立 Docker 环境从空 MySQL 启动，迁移至 `a62df6c4bd95`。五角色登录后通过 nginx 完成航线 KML、任务 `T20261129001`、检测 #1、复核评估和工单 `WO20261129001` 的六个事件，核对 Excel 导出中的已闭环数。未登录、角色越权、待复核高危病害建单、重复审批分别按接口规则返回 401、403 或 409。
- 两套真实主模型完成 A → B → A 切换并各自登记。检测详情保留每次推理的模型指纹，发布审计保留前后值和拒绝结果。移除验收权重后，检测返回 503 且无新检测结果。用样本影像制作的短视频跑通逐帧检测和带框视频下载。
- 数据库备份恢复到独立数据库后核对迁移版本、任务、已关闭工单和检测指纹。影像、视频卷解包后的文件 SHA-256 与原数据一致。本机自签证书验证 HTTPS、HTTP 301 跳转、安全响应头和登录限流。
- 独立环境使用本机证书和样本素材。目标服务器证书、域名、地图 Key 和现场录像仍需现场验收。生产依赖审计仍报告 ECharts 一项中等级告警，建议单独验证主版本升级对看板的影响。
