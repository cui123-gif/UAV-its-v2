# Enterprise Video Inspection and AI Assistant Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Deliver unique multi-device role credentials, a real-drone cockpit entry, persisted asynchronous video disease detection, and the restored enterprise “小路” LLM assistant.

**Architecture:** Extend the existing FastAPI/SQLAlchemy backend with server-owned demo credential configuration, persistent video jobs plus frame associations, an in-process single-worker video processor, and an OpenAI-compatible LLM proxy. Extend the Vue 3 application with a role-aware video workflow, a licensed real-drone cockpit control, and a global authenticated assistant panel while reusing existing Image/Detection/Task business records.

**Tech Stack:** Python 3.11+, FastAPI, SQLAlchemy 2, MySQL 8, OpenCV headless, httpx, Vue 3, Pinia, Vue Router, Element Plus, Axios, Vitest, marked, DOMPurify.

**Spec:** `docs/superpowers/specs/2026-11-02-enterprise-login-video-inspection-design.md`

## Global Constraints

- Never commit live passwords, `LLM_API_KEY`, JWT secrets, or model credentials; real local values live only in ignored `backend/.env`.
- Demo password login and one-click demo login must coexist; one-click remains unavailable outside `dev|demo` even if enabled.
- No fake detections, fake disease frames, or fake LLM output. Model/service failures are visible failures.
- Raw videos live outside the publicly mounted `/uploads`; only positive keyframes enter the existing Image pipeline.
- All write operations are restricted to `admin`/`operator`; all authenticated roles may read video history.
- LLM level language must use v2 `LEVELS`: I/1 轻微, II/2 一般, III/3 严重, IV/4 危急.
- Existing API, RBAC, audit, password gate, refresh-token rotation, image detection, review, assessment and report behavior must remain compatible.
- Every production behavior follows RED → GREEN → REFACTOR and ends with the full relevant suite.

## Review Focus

- Interrupted/crashed video jobs must not stay `processing` forever or duplicate prior positive frames on retry.
- Oversized, empty, corrupt, duplicate or unsupported video uploads must clean temporary files and return deterministic errors.
- Model downtime after some positive frames must preserve traceability and make retry cleanup complete.
- LLM client input must reject client `system` prompts, bound context/cost, keep secrets out of responses/logs, and isolate browser history by user.
- Cross-role UI states must never expose write controls or another account’s local chat history.

---

### Task 1: Enterprise Demo Credentials and Login UI

**Files:**
- Modify: `backend/app/core/config.py`
- Modify: `backend/app/core/demo_accounts.py`
- Modify: `backend/app/seed.py`
- Modify: `backend/app/api/auth.py`
- Modify: `backend/scripts/reset_demo.py`
- Modify: `backend/.env.example`
- Modify: `backend/tests/test_demo_login.py`
- Modify: `backend/tests/test_seed_demo_accounts.py`
- Modify: `frontend/src/config/roles.js`
- Modify: `frontend/src/views/login/LoginView.vue`
- Modify: `frontend/src/stores/auth.test.js`
- Create: `frontend/src/views/login/LoginView.test.js`

**Interfaces:**
- Produces: `Settings.demo_passwords: dict[str, str]` (or equivalent role-specific accessor) with empty-safe values.
- Produces: `DEMO_ACCOUNTS[role].username/real_name/password_setting` metadata, never password values.
- Preserves: `POST /api/auth/login`, `POST /api/auth/demo-login`, `_issue_tokens()` multi-session behavior.

- [ ] **Step 1: Write failing backend tests for configured passwords and ordinary demo login**

Add tests asserting a newly seeded demo account hashes its role-specific configured password, `/auth/login` accepts it, two logins create two active refresh-token rows, and absent password configuration does not create a manually usable default secret.

- [ ] **Step 2: Run the focused backend tests and verify RED**

Run: `python -m pytest backend/tests/test_demo_login.py backend/tests/test_seed_demo_accounts.py -q`

Expected: FAIL because demo accounts are explicitly rejected from ordinary login and password settings do not exist.

- [ ] **Step 3: Implement server-owned credential configuration and explicit reset**

Add the five environment variables from the spec. Seed new accounts with configured values when present, keep `must_change_password=False`, remove the ordinary-login rejection, and make `reset_demo.py` require/validate five distinct strong configured passwords before updating existing demo accounts. Never reset passwords during every startup.

- [ ] **Step 4: Run backend credential tests and verify GREEN**

Run: `python -m pytest backend/tests/test_demo_login.py backend/tests/test_seed_demo_accounts.py -q`

Expected: PASS.

- [ ] **Step 5: Write failing frontend test for role credential selection**

Assert that selecting a role fills only its username, never places a password in DOM/source state, keeps a separate dev-only one-click action, and labels the page as enterprise secure access.

- [ ] **Step 6: Run frontend test and verify RED**

Run: `npm test -- --run src/views/login/LoginView.test.js`

Expected: FAIL because cards currently only perform one-click login.

- [ ] **Step 7: Implement the enriched login role selector**

Split each role card into “使用此账号” (fills username and focuses password) and dev-only “一键演示”; show role username/permission summary and multi-terminal session copy without embedding passwords.

- [ ] **Step 8: Run frontend tests and verify GREEN**

Run: `npm test -- --run src/views/login/LoginView.test.js src/stores/auth.test.js`

Expected: PASS.

- [ ] **Step 9: Commit Task 1**

```bash
git add backend frontend
git commit -m "feat: add enterprise role credentials"
```

---

### Task 2: Persistent Video Job and Private Storage Foundation

**Files:**
- Create: `backend/app/models/video_inspection.py`
- Modify: `backend/app/models/__init__.py`
- Modify: `backend/app/core/config.py`
- Modify: `backend/app/core/constants.py`
- Create: `backend/app/services/video_storage.py`
- Create: `backend/tests/test_video_storage.py`
- Create: `backend/tests/test_video_models.py`
- Modify: `backend/requirements.txt`

**Interfaces:**
- Produces: `VideoInspectionJob.to_dict() -> dict`.
- Produces: `VideoJobFrame(job_id, image_id, frame_index, timestamp_ms)` association.
- Produces: `save_video_upload(upload: UploadFile, task_code: str) -> StoredVideo` and `delete_private_video(path: str) -> None`.
- Produces: `video:write` permission for `admin`, `operator`.

- [ ] **Step 1: Write failing model/storage tests**

Cover table metadata, job state serialization, private-path containment, MP4/MOV/AVI/MKV acceptance, extension/MIME mismatch rejection, empty file, 1MB chunking, configured size limit, SHA-256, and temporary-file cleanup after failure.

- [ ] **Step 2: Run focused tests and verify RED**

Run: `python -m pytest backend/tests/test_video_models.py backend/tests/test_video_storage.py -q`

Expected: FAIL because models/storage do not exist.

- [ ] **Step 3: Implement models, settings, permission and streaming private storage**

Add `video_max_mb=1024`, `video_private_dir=private_uploads`, `video_max_sampled_frames`, and ensure resolved destinations remain under the configured directory. Add `opencv-python-headless` to backend requirements.

- [ ] **Step 4: Run focused tests and verify GREEN**

Run: `python -m pytest backend/tests/test_video_models.py backend/tests/test_video_storage.py -q`

Expected: PASS.

- [ ] **Step 5: Commit Task 2**

```bash
git add backend
git commit -m "feat: add persistent video inspection jobs"
```

---

### Task 3: Video Sampling, Model Inference and Disease Persistence

**Files:**
- Create: `backend/app/services/video_inspection.py`
- Modify: `backend/app/services/storage.py`
- Modify: `backend/app/services/detect_pipeline.py`
- Create: `backend/tests/test_video_inspection_service.py`

**Interfaces:**
- Consumes: `VideoInspectionJob`, `VideoJobFrame`, private stored video, `ai_client.detect_image()`, `save_detections()`.
- Produces: `process_video_job(job_id: int) -> None` with its own `SessionLocal`.
- Produces: `cleanup_job_results(db: Session, job: VideoInspectionJob) -> None`.
- Produces: `recover_interrupted_jobs(db: Session) -> int`.
- Produces: generated-frame storage helper returning an existing `Image` row.

- [ ] **Step 1: Write failing processor tests**

Use a real temporary short video generated with OpenCV and a deterministic injected detector. Assert sample interval/frame cap, single-worker serialization, progress, positive-only Image creation, Detection creation, `Task.image_count`, association rows, zero-detection completion, unknown total-frame fallback, corrupt-video failure, partial model failure, restart recovery, and cleanup/retry idempotency.

- [ ] **Step 2: Run processor tests and verify RED**

Run: `python -m pytest backend/tests/test_video_inspection_service.py -q`

Expected: FAIL because processor does not exist.

- [ ] **Step 3: Implement minimal processor and deterministic cleanup**

Use a module-level one-worker executor/semaphore. Persist state before and throughout processing; write each positive frame and its `VideoJobFrame` in one transaction where practical. On retry, traverse association rows rather than trusting cached JSON.

- [ ] **Step 4: Run processor tests and verify GREEN**

Run: `python -m pytest backend/tests/test_video_inspection_service.py -q`

Expected: PASS.

- [ ] **Step 5: Run existing image/detection regression tests**

Run: `python -m pytest backend/tests/test_detect_pipeline.py -q`

Expected: PASS.

- [ ] **Step 6: Commit Task 3**

```bash
git add backend
git commit -m "feat: process video inspection frames"
```

---

### Task 4: Video Inspection REST API

**Files:**
- Create: `backend/app/api/video_inspections.py`
- Create: `backend/app/schemas/video_inspection.py`
- Modify: `backend/app/main.py`
- Create: `backend/tests/test_video_inspection_api.py`

**Interfaces:**
- Produces: `POST /api/video-inspections` (202), `GET /api/video-inspections`, `GET /api/video-inspections/{id}`, `POST /api/video-inspections/{id}/retry` (202).
- Detail response: job fields plus `results: [{image, detections, frame_index, timestamp_ms}]`.
- Duplicate error: HTTP 409 with `detail.message` and `detail.existing_job_id`.

- [ ] **Step 1: Write failing API tests**

Cover authentication, `video:write`, valid upload, missing task, invalid file, duplicate checksum, all-role list/detail reads, structured results without N+1 behavior, retry state validation, retry permission and audit records.

- [ ] **Step 2: Run API tests and verify RED**

Run: `python -m pytest backend/tests/test_video_inspection_api.py -q`

Expected: FAIL with missing router.

- [ ] **Step 3: Implement router/schema and lifespan recovery**

Queue background processing only after the job transaction commits. During startup call `recover_interrupted_jobs()` after schema creation and seed.

- [ ] **Step 4: Run API tests and verify GREEN**

Run: `python -m pytest backend/tests/test_video_inspection_api.py -q`

Expected: PASS.

- [ ] **Step 5: Commit Task 4**

```bash
git add backend
git commit -m "feat: expose asynchronous video inspection API"
```

---

### Task 5: Video Inspection Frontend Workflow

**Files:**
- Modify: `frontend/src/api/business.js`
- Modify: `frontend/src/router/index.js`
- Modify: `frontend/src/layouts/MainLayout.vue`
- Create: `frontend/src/views/video/VideoInspectionView.vue`
- Create: `frontend/src/components/video/VideoJobCard.vue`
- Create: `frontend/src/components/video/DetectionFrameCard.vue`
- Create: `frontend/src/views/video/VideoInspectionView.test.js`

**Interfaces:**
- Produces: `videoInspectionsApi.list/get/upload/retry`.
- Produces: route `/video-inspections` for all roles; write controls use `auth.can('video:write')`.

- [ ] **Step 1: Write failing component tests**

Assert task-required upload, extension/size client checks, multipart fields, upload progress, 2-second polling only for active jobs, all status/empty/error states, write-control RBAC, positive-frame bbox rendering, retry, and detection navigation.

- [ ] **Step 2: Run tests and verify RED**

Run: `npm test -- --run src/views/video/VideoInspectionView.test.js`

Expected: FAIL because page/API do not exist.

- [ ] **Step 3: Implement the video workflow**

Build a responsive dark command-workbench page with upload dropzone, task selector, sampling control, job timeline, metrics and real result cards. Cancel pollers on unmount and do not create mock result cards.

- [ ] **Step 4: Run tests and verify GREEN**

Run: `npm test -- --run src/views/video/VideoInspectionView.test.js`

Expected: PASS.

- [ ] **Step 5: Commit Task 5**

```bash
git add frontend
git commit -m "feat: add video inspection workspace"
```

---

### Task 6: Real Drone Cockpit Control and Rich Navigation

**Files:**
- Add: `frontend/src/assets/images/uav-drone-real.<png|webp>`
- Modify: `docs/assets-attribution.md`
- Modify: `frontend/src/components/cockpit/AerialInspectionScene.vue`
- Modify: `frontend/src/components/cockpit/RoleCockpit.vue`
- Modify: `frontend/src/components/cockpit/cockpit.test.js`
- Modify: `frontend/src/styles/index.css`

**Interfaces:**
- Produces: `open-video-inspection` event from the drone control.
- Consumes: Vue router navigation mappings from the spec.

- [ ] **Step 1: Find and verify a commercially usable real-drone asset**

Record source URL, author, license and any attribution obligation before adding the optimized local asset. Do not use an unlicensed search-result image.

- [ ] **Step 2: Write failing cockpit interaction tests**

Assert the drone image has button semantics/accessibility text, click emits/navigates to `/video-inspections`, detection clicks do not trigger drone navigation, risk rings/task chain/model/alert mappings are real, and decorative telemetry remains labeled as demo.

- [ ] **Step 3: Run test and verify RED**

Run: `npm test -- --run src/components/cockpit/cockpit.test.js`

Expected: FAIL because no drone control exists.

- [ ] **Step 4: Implement visual layers and navigation**

Add a responsive real-drone cutout above the road, rotor rings, hover/focus/float states, target lines, upload CTA, distinct vision/LLM states and clickable data panels. Respect reduced-motion preference.

- [ ] **Step 5: Run test and verify GREEN**

Run: `npm test -- --run src/components/cockpit/cockpit.test.js`

Expected: PASS.

- [ ] **Step 6: Commit Task 6**

```bash
git add frontend docs/assets-attribution.md
git commit -m "feat: add interactive real-drone cockpit"
```

---

### Task 7: Enterprise LLM Backend and Compatible AI APIs

**Files:**
- Modify: `backend/app/core/config.py`
- Modify: `backend/app/core/constants.py`
- Create: `backend/app/services/llm_client.py`
- Create: `backend/app/services/ai_context.py`
- Create: `backend/app/api/ai.py`
- Create: `backend/app/schemas/ai.py`
- Modify: `backend/app/main.py`
- Modify: `backend/.env.example`
- Create: `backend/tests/test_ai_api.py`
- Create: `backend/tests/test_ai_context.py`

**Interfaces:**
- Produces: `GET /api/ai/status`, `POST /api/ai/chat`, `POST /api/ai/report`.
- Produces: `LLMClient.chat(messages, temperature, max_tokens) -> str`.
- Produces: `build_report_context(db, task_id) -> {summary, detections, orders, truncated}`.
- Produces: `ai:report` for admin/reviewer/decision.

- [ ] **Step 1: Write failing AI client/API/context tests**

Assert disabled/unconfigured status, combined `vision` status, no key/base-secret leakage, only user/assistant roles, server-owned prompt, 12-message/length limits, v2 level wording, 10/min chat and 3/min report rate limits, upstream error mapping, 1200/2500 token caps, task existence, 50 detection/20 order context caps, truncation metadata, report RBAC and audit without content/secrets.

- [ ] **Step 2: Run tests and verify RED**

Run: `python -m pytest backend/tests/test_ai_api.py backend/tests/test_ai_context.py -q`

Expected: FAIL because AI router/client do not exist.

- [ ] **Step 3: Implement OpenAI-compatible server proxy and bounded real-data context**

Use httpx with configured timeout and bearer key. Keep provider responses behind the v2 error envelope and never return raw provider payload containing metadata not required by the UI.

- [ ] **Step 4: Run tests and verify GREEN**

Run: `python -m pytest backend/tests/test_ai_api.py backend/tests/test_ai_context.py -q`

Expected: PASS.

- [ ] **Step 5: Commit Task 7**

```bash
git add backend
git commit -m "feat: restore enterprise AI assistant APIs"
```

---

### Task 8: Global “小路” Vue Assistant

**Files:**
- Modify: `frontend/package.json`
- Modify: `frontend/package-lock.json`
- Modify: `frontend/src/api/business.js`
- Create: `frontend/src/components/assistant/AiAssistant.vue`
- Create: `frontend/src/components/assistant/useAiHistory.js`
- Create: `frontend/src/components/assistant/AiAssistant.test.js`
- Modify: `frontend/src/layouts/MainLayout.vue`
- Modify: `frontend/src/styles/index.css`

**Interfaces:**
- Produces: `aiApi.status/chat/report` with 40-second timeout.
- Produces: user-scoped history key `uavits.ai.history.<userId>`.
- Produces: global assistant open event usable by cockpit model-state control.

- [ ] **Step 1: Install sanitizer-backed Markdown dependencies**

Run: `npm install marked dompurify`

- [ ] **Step 2: Write failing assistant tests**

Assert authenticated-only mount, panel toggle/minimize/clear, model status, disabled unconfigured state, quick prompts, task selection for reports, 40-second request config, user-scoped history, safe Markdown sanitization, loading/error states, report copy/download and permission-based report action.

- [ ] **Step 3: Run tests and verify RED**

Run: `npm test -- --run src/components/assistant/AiAssistant.test.js`

Expected: FAIL because assistant components do not exist.

- [ ] **Step 4: Implement the global assistant**

Port the useful v1 interaction language into Vue, not its browser-key settings. Render sanitized Markdown, cap local history, expose “仅供辅助决策” copy, and integrate the cockpit status control.

- [ ] **Step 5: Run tests and verify GREEN**

Run: `npm test -- --run src/components/assistant/AiAssistant.test.js`

Expected: PASS.

- [ ] **Step 6: Commit Task 8**

```bash
git add frontend
git commit -m "feat: restore Xiaolu AI assistant"
```

---

### Task 9: Local Secrets, Documentation and End-to-End Verification

**Files:**
- Modify: `README.md`
- Modify: `docs/assets-attribution.md`
- Modify: ignored `backend/.env` locally only

**Interfaces:**
- Consumes all prior tasks.
- Produces a locally usable five-account setup and documented video/LLM configuration.

- [ ] **Step 1: Write the five agreed unique passwords and safe LLM placeholders to local `.env`**

Set the passwords supplied in chat. Do not invent or commit an LLM key; leave `LLM_ENABLED=false` until the user supplies one.

- [ ] **Step 2: Run the explicit demo reset script**

Run the reset command documented by `backend/scripts/reset_demo.py`; verify all five password logins and two concurrent sessions for one role.

- [ ] **Step 3: Update operational documentation**

Document accounts without placing live passwords in tracked files, environment variables, private video storage, supported formats/limits, model dependency, AI assistant configuration, cloud-data boundary, start/stop and recovery behavior.

- [ ] **Step 4: Run the complete backend suite**

Run: `python -m pytest backend/tests -q`

Expected: all tests PASS.

- [ ] **Step 5: Run the complete frontend suite**

Run: `npm test -- --run`

Expected: all tests PASS.

- [ ] **Step 6: Build production frontend**

Run: `npm run build`

Expected: successful Vite build with no build errors.

- [ ] **Step 7: Run a real local API/UI smoke test**

Start backend/AI/frontend. Verify five password logins, one-click dev entry, drone navigation, video upload and status polling with a short actual video. If model weights are absent, verify truthful failed state rather than fabricate results. Verify assistant unconfigured state; if a real LLM key is available, test one chat and one report without exposing it.

- [ ] **Step 8: Perform responsive visual QA**

Inspect login, cockpit, video page and assistant at 1366×768, 1920×1080 and a narrow mobile width; fix clipping, focus order and reduced-motion behavior.

- [ ] **Step 9: Commit Task 9**

```bash
git add README.md docs/assets-attribution.md
git commit -m "docs: document enterprise inspection workflows"
```

- [ ] **Step 10: Request whole-branch code review and apply one correction pass**

Review focus: security boundaries, job cleanup/idempotency, RBAC, truthful empty/failure states, LLM prompt safety, secret handling and UI accessibility.
