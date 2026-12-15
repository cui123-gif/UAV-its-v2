# 崔航平台与业务流程实施计划

Spec: `docs/superpowers/specs/2026-11-25-cui-platform-engineering-design.md`

## 文件边界

- `backend/app/services/state_machine.py`：任务允许动作与非法转移结构。
- `backend/app/api/tasks.py`：409 契约、事务锁与进度约束。
- `backend/app/api/orders.py`：工单状态约束、检测关联、事件和竞争保护。
- `backend/app/api/auth.py`, `backend/app/core/deps.py`, `backend/app/api/users.py`：令牌一次性消费与用户角色变动后的会话行为。
- `frontend/src/router/index.js`, `frontend/src/stores/auth.js`：路由权限与账户状态同步。
- `backend/app/seed.py`, `backend/app/core/config.py`, `docker-compose.yml`, `deploy/`：生产启动配置、密钥、空库引导。
- `backend/tests/`, `frontend/src/` 测试：关键业务验收。
- `docs/`：接口矩阵、部署与实际验收记录。

## 任务 1 状态机契约

先写 API 失败测试：已完成任务执行 `start` 返回 409，响应包含当前状态和允许动作；暂停后 `resume` 保持断点约束；完成时进度不可被传入值覆盖。再修改单入口，运行任务测试。

## 任务 2 工单闭环

先写 API 失败测试：无检测记录不能建单，非决策者不能审批，重复审批只留一条事件，错误动作返回 409 与允许动作。再用行锁/条件状态更新将状态与事件放进一次事务，并验证归属与执行人。运行工单及数据联动测试。

## 任务 3 身份与权限

先写失败测试：两个 refresh 使用相同令牌仅一次成功，角色修改后旧客户端下次导航刷新权限；账号停用后 API 立刻 401。再实现原子令牌撤销和前端身份同步。运行鉴权及前端路由测试。

## 任务 4 交付与审计

先为生产环境配置校验、空库管理员引导写失败测试；移除生产默认密钥及公开数据库/AI 端口，提供 `.env.example` 和初始化指令。核对航线/KML已有测试、七页接口与权限；补充 A-R1–A-R6 验收矩阵。运行后端全套、前端全套及构建，并执行可用的容器配置校验。

## 全局约束

保留当前工作树中的 B/C 功能和权重，不重置、不提交无关文件；不将七类模型写成精度达标。生产启动若缺少必要密钥应明确失败，开发环境保留现有演示便捷性。所有测试需使用隔离数据库，避免写入当前业务库。
