# UAV Cockpit and Role Login Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build a secure five-role one-click demo login and an interactive drone-aerial inspection cockpit while preserving the existing RBAC-backed business application.

**Architecture:** Extend the existing FastAPI authentication and dashboard contracts, then build a reusable Vue cockpit shell driven by role configuration. Demo visuals remain explicitly isolated from persisted business data; runtime capabilities and every business metric come from the backend.

**Tech Stack:** FastAPI, SQLAlchemy, Pydantic, pytest, Vue 3, Pinia, Element Plus, ECharts, Vitest, Vue Test Utils, CSS/SVG animation.

**Spec:** `docs/superpowers/specs/2026-11-01-uav-cockpit-role-login-design.md`

## Global Constraints

- The center scene must use an aerial drone road perspective, never a driver or vehicle perspective.
- Demo login is available only when normalized `APP_ENV` is `dev` or `demo` and `DEMO_LOGIN_ENABLED=true`; default is false.
- Formal `admin` must never be used by demo login; admin demo maps to `demo_admin01`.
- No demo password may appear in frontend source, built assets, README, or requests.
- Business statistics must come from database aggregation; empty databases render zero/empty states.
- Demo telemetry and boxes must always display “场景演示” and never persist to the database.
- Backend permission checks remain authoritative.
- Reduced-motion preferences disable every decorative animation.
- Use an attributed, locally stored, licensed aerial road image.

## Review Focus

- Unknown/production environment with the demo flag enabled must still return 404 for demo login; covered in Task 2.
- Missing, disabled, or role-tampered demo accounts must not authenticate or leak account state; covered in Task 2.
- A normal admin with `must_change_password=true` must not bypass the password gate; covered in Task 4.
- Empty/failing dashboard APIs must not create fake trends or green online status; covered in Tasks 3 and 7.
- Timers, ResizeObserver, ECharts, and page visibility polling must be cleaned up; covered in Tasks 5 and 7.

---

### Task 1: Establish test foundations and repository baseline

**Files:**
- Modify: `backend/requirements.txt`
- Create: `backend/tests/conftest.py`
- Create: `backend/tests/test_health.py`
- Modify: `frontend/package.json`
- Modify: `frontend/package-lock.json`
- Create: `frontend/vitest.config.js`
- Create: `frontend/src/test/setup.js`

**Interfaces:**
- Produces: `pytest` backend command and `npm run test` frontend command used by later tasks.

- [ ] **Step 1: Add a failing backend health contract test** asserting `GET /api/health` returns `ok`, `service`, and `capabilities.demo_login`.
- [ ] **Step 2: Run `backend\.venv\Scripts\python.exe -m pytest backend/tests/test_health.py -v` and verify it fails because capabilities are absent.
- [ ] **Step 3: Add pytest/httpx test dependencies and an isolated SQLite test-app fixture with dependency-overridden sessions and transaction cleanup.**
- [ ] **Step 4: Add Vitest, Vue Test Utils, jsdom, a test setup file, and `npm run test`.**
- [ ] **Step 5: Run the backend failing test again to confirm the harness works and the expected contract still fails.**
- [ ] **Step 6: If Git is still absent, run `git init`, inspect `.gitignore`, and commit the pre-feature baseline without generated files or secrets.**

### Task 2: Secure runtime-gated demo authentication

**Files:**
- Modify: `backend/app/core/config.py`
- Modify: `backend/app/schemas/auth.py`
- Modify: `backend/app/api/auth.py`
- Modify: `backend/app/main.py`
- Modify: `backend/app/seed.py`
- Modify: `backend/scripts/reset_demo.py`
- Modify: `backend/.env.example`
- Modify: `docker-compose.yml`
- Create: `backend/tests/test_demo_login.py`
- Modify: `backend/tests/test_health.py`

**Interfaces:**
- Produces: `Settings.demo_login_available: bool`.
- Produces: `DemoLoginIn(role: Literal[...])`.
- Produces: `POST /api/auth/demo-login -> TokenOut`.
- Produces: `GET /api/health.capabilities.demo_login: bool`.
- Produces: shared `DEMO_ACCOUNTS` role configuration used by seed and reset script.

- [ ] **Step 1: Write failing tests** for the env/flag truth table, five fixed roles returning five distinct JWT subjects, invalid role 422, production/unknown env 404, missing/disabled/role-mismatched account 404, refresh-token creation, last-login update, and `demo_login` audit.
- [ ] **Step 2: Run the focused tests and verify every failure is caused by missing demo-login behavior.**
- [ ] **Step 3: Implement `demo_login_available`, the role schema, fixed mappings, idempotent seed, and the endpoint using `_issue_tokens()` without password verification.**
- [ ] **Step 4: Extend health capabilities and synchronize `.env.example`, Docker production false, reset script, and README security guidance.**
- [ ] **Step 5: Run `pytest backend/tests/test_demo_login.py backend/tests/test_health.py -v` and verify all pass.**
- [ ] **Step 6: Commit the demo authentication slice.**

### Task 3: Correct dashboard truthfulness and permission boundaries

**Files:**
- Modify: `backend/app/api/dashboard.py`
- Modify: `backend/app/api/system.py`
- Modify: `backend/app/api/report.py`
- Modify: `frontend/src/views/report/ReportView.vue`
- Create: `backend/tests/test_dashboard_contract.py`
- Create: `backend/tests/test_permissions.py`

**Interfaces:**
- Produces: `/dashboard/stats` fields `cards`, `tables`, `trends`, `distributions`, `generated_at`.
- Produces: system read endpoints guarded by `system:manage` and report export guarded by `report:export`.

- [ ] **Step 1: Write failing tests** for request-time date calculation, Review-based today count, reviewed Assessment-based risk distribution, truthful empty arrays, `generated_at`, system read 403, and report export 403.
- [ ] **Step 2: Run focused tests and confirm expected failures.**
- [ ] **Step 3: Replace module-level `TODAY`, correct role labels and queries, add real aggregate series/distributions, and preserve empty states.**
- [ ] **Step 4: Apply backend permission dependencies and hide the frontend export button unless `auth.can('report:export')`.**
- [ ] **Step 5: Run focused tests and the full backend suite.**
- [ ] **Step 6: Commit the dashboard and permission slice.**

### Task 4: Five-role login experience and mandatory password gate

**Files:**
- Modify: `frontend/src/api/index.js`
- Modify: `frontend/src/stores/auth.js`
- Rewrite: `frontend/src/views/login/LoginView.vue`
- Modify: `frontend/src/layouts/MainLayout.vue`
- Create: `frontend/src/config/roles.js`
- Create: `frontend/src/views/login/LoginView.test.js`
- Create: `frontend/src/stores/auth.test.js`
- Create: `frontend/src/layouts/MainLayout.test.js`

**Interfaces:**
- Consumes: `/api/health.capabilities.demo_login` and `/auth/demo-login` from Task 2.
- Produces: `auth.demoLogin(role: RoleKey)` and `auth.demoLoginEnabled`.
- Produces: shared role metadata for login cards and cockpit configuration.

- [ ] **Step 1: Write failing component/store tests** for capability-controlled cards, exactly five role values, demo login payload containing only role, per-card loading, failure fallback, manual login, keyboard activation, and mandatory password gate.
- [ ] **Step 2: Run `npm --prefix frontend run test -- LoginView auth MainLayout` and verify failures are behavioral.**
- [ ] **Step 3: Implement API/store capability loading and demo login token handling.**
- [ ] **Step 4: Build the split-screen aerial login page with accessible role cards and a preserved manual form.**
- [ ] **Step 5: Implement a non-dismissible password gate with logout escape; reload `/auth/me` after a successful password change.**
- [ ] **Step 6: Run focused and full frontend tests.**
- [ ] **Step 7: Commit the login and password-gate slice.**

### Task 5: Cockpit primitives and lifecycle-safe animation

**Files:**
- Create: `frontend/src/components/cockpit/TechPanel.vue`
- Create: `frontend/src/components/cockpit/MetricCard.vue`
- Create: `frontend/src/components/cockpit/TrendChart.vue`
- Create: `frontend/src/components/cockpit/AerialInspectionScene.vue`
- Create: `frontend/src/components/cockpit/useLiveClock.js`
- Create: `frontend/src/components/cockpit/cockpit.test.js`
- Create: `frontend/src/assets/images/uav-road-aerial.jpg`
- Create: `docs/assets-attribution.md`

**Interfaces:**
- Produces: scene props `sceneMode`, `telemetry`, `routePoints`, `detections`, `playing`, `showDetections` and toggle/select emits.
- Produces: normalized 0–1 scene coordinates.
- Produces: `TrendChart` cleanup and `useLiveClock()` cleanup contracts.

- [ ] **Step 1: Find and verify a licensed real drone-aerial road image, save it locally, and record source/author/license.**
- [ ] **Step 2: Write failing tests** for the “场景演示” label, normalized-box rendering, playback/layer events, reduced-motion class, clock cleanup, ResizeObserver resize, chart empty state, and ECharts dispose.
- [ ] **Step 3: Run focused tests and verify expected failures.**
- [ ] **Step 4: Implement the four primitives, CSS/SVG scan/route effects, live clock, and ECharts lifecycle.**
- [ ] **Step 5: Run focused and full frontend tests.**
- [ ] **Step 6: Commit the cockpit primitive slice.**

### Task 6: Role-aware cockpit home and professional dark shell

**Files:**
- Create: `frontend/src/components/cockpit/RoleCockpit.vue`
- Create: `frontend/src/config/roleCockpit.js`
- Modify: `frontend/src/views/home/HomeRouter.vue`
- Remove role-specific duplication from: `frontend/src/views/home/AdminHome.vue`, `OperatorHome.vue`, `ReviewerHome.vue`, `DecisionHome.vue`, `ViewerHome.vue`
- Modify: `frontend/src/layouts/MainLayout.vue`
- Modify: `frontend/src/styles/index.css`
- Create: `frontend/src/components/cockpit/RoleCockpit.test.js`

**Interfaces:**
- Consumes: Task 3 dashboard contract and Task 5 cockpit primitives.
- Produces: one role-configured home view using real cards/tables/trends/distributions and existing routes.

- [ ] **Step 1: Write failing tests** that each role renders its correct title/actions, no unauthorized action, empty real-data state, retry state, system status unknown on failure, and “场景演示” remains visible.
- [ ] **Step 2: Run focused tests and verify failures.**
- [ ] **Step 3: Implement role configuration and `RoleCockpit` data loading without synthetic statistics.**
- [ ] **Step 4: Replace duplicated role homes and style the global dark professional shell with clear table/form contrast.**
- [ ] **Step 5: Run focused and full frontend tests.**
- [ ] **Step 6: Commit the role cockpit slice.**

### Task 7: Polling, responsiveness, accessibility, and visual verification

**Files:**
- Modify: `frontend/src/layouts/MainLayout.vue`
- Modify: `frontend/src/components/cockpit/RoleCockpit.vue`
- Modify: `frontend/src/styles/index.css`
- Create: `frontend/tests/visual/cockpit.spec.js`
- Modify: `frontend/package.json`

**Interfaces:**
- Produces: 60-second visibility-aware polling, truthful health state, responsive 1920/1366/<1200 layouts, and screenshot checks.

- [ ] **Step 1: Write failing tests** for visibility pause/resume, immediate refresh, timer cleanup, visible focus, aria labels, and reduced-motion behavior.
- [ ] **Step 2: Run tests and confirm expected failures.**
- [ ] **Step 3: Implement polling and responsive/accessibility rules.**
- [ ] **Step 4: Add Playwright visual checks for login and all five role homes at 1366×768 and 1920×1080.**
- [ ] **Step 5: Run unit tests, build, and visual checks; inspect screenshots for clipping and non-aerial imagery.**
- [ ] **Step 6: Commit the visual verification slice.**

### Task 8: Batch detection regression fix

**Files:**
- Modify: `backend/app/services/detect_pipeline.py`
- Create: `backend/tests/test_detect_pipeline.py`

**Interfaces:**
- Produces: `detect_batch()` result with correct `total=len(images)` for empty, full-success, and partial-failure batches.

- [ ] **Step 1: Write failing tests** reproducing the undefined `total` path and asserting empty/full/partial result counts.
- [ ] **Step 2: Run focused tests and verify the existing code raises `NameError`.**
- [ ] **Step 3: Implement the minimal `total = len(images)` fix without changing concurrency behavior.**
- [ ] **Step 4: Run focused and full backend tests.**
- [ ] **Step 5: Commit the regression fix.**

### Task 9: Final integration verification and documentation

**Files:**
- Modify: `README.md`
- Modify: `docs/assets-attribution.md`

**Interfaces:**
- Consumes all prior tasks; produces reproducible setup and verification instructions.

- [ ] **Step 1: Update documentation** for demo-mode enablement, formal login, role behavior, image attribution, test commands, and the demo/live data boundary.
- [ ] **Step 2: Run `backend\.venv\Scripts\python.exe -m pytest backend/tests -v`.**
- [ ] **Step 3: Run `npm --prefix frontend run test -- --run`.**
- [ ] **Step 4: Run `npm --prefix frontend run build`.**
- [ ] **Step 5: Start the stack in demo mode and run Playwright visual checks at both required resolutions.**
- [ ] **Step 6: Inspect `git status`, verify no secrets/generated uploads/weights are staged, and review the complete diff against the design.**
- [ ] **Step 7: Commit the documentation and final integration state.**
