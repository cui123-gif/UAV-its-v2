# External ONNX Model Integration Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** Allow vetted external ONNX detectors to supplement the deployed seven-class model without silently changing class meaning or replacing working coverage.

**Architecture:** Keep the current `MODEL_PATH` primary detector. Load optional extra ONNX detectors from a local manifest at AI-service startup, each with SHA-256, declared license, source label order, explicit business-class map, and calibrated thresholds. Run extras for both image and video batch APIs, merge boxes by business class, and report each detector's load state in `/health`. A configured but invalid extra is visible as degraded and never produces detections.

**Tech Stack:** FastAPI, ONNX Runtime, NumPy, pytest, existing `inference.py` decoder.

**Spec:** `docs/detection-coverage.md` GitHub candidate audit and business taxonomy.

## Global Constraints

- Do not change the default seven-class weight or claim an external model meets SRS thresholds without same-domain test results.
- No `.pt` deserialization in the serving process; ONNX only.
- Source class order must come from ONNX metadata or a manifest explicitly paired with a SHA-256 digest.
- Keep the `/detect` and `/detect-batch` response contracts used by the backend.

## Review Focus

- Unknown or ambiguous class mapping must fail to load.
- Wrong digest, incompatible output shape, or missing model must appear in health.
- One failed optional model must not suppress the working primary model.
- Static batch models must process each frame, dynamic ones may process a batch.
- Duplicate boxes from different models should be removed per business class.

### Task 1: Loader and frame inference

**Files:** Create `ai-service/external_models.py`; create `ai-service/tests/test_external_models.py`.

- [x] Write failing tests for digest, class map, output shape, static/dynamic batch, and duplicate merge.
- [x] Run the tests to confirm failure.
- [x] Implement manifest validation and ONNX inference adapter.
- [x] Run the tests to confirm passing.

### Task 2: Service integration

**Files:** Modify `ai-service/app.py`; modify `ai-service/tests/test_batch_detect.py`; add integration tests.

- [x] Write failing tests for image, video batch, health coverage, and degraded optional model.
- [x] Run the tests to confirm failure.
- [x] Integrate optional detectors while preserving the primary response contract.
- [x] Run the AI-service test suite.

### Task 3: Operations and UI truthfulness

**Files:** Create `weights/external-models.example.json`; modify `weights/README.md`, `docs/detection-coverage.md`, `frontend/src/views/system/ModelManage.vue`.

- [x] Document SHA-256, class map, and deployment steps.
- [x] Show loaded and failed detector state; explain that database version registration alone does not reload AI weights.
- [x] Run frontend tests/build and inspect health with the default model.

**Verification record:** Default manifest empty; real legacy GitHub ONNX loaded in an isolated manifest and served through image and two-frame video API without changing deployment. SQLite Alembic upgrade reached `e128d4a7c9b2` and created the provenance column. Backend 181 tests passed; AI service 18 passed, 1 skipped; frontend 99 passed and Vite build passed. Compose configuration and PowerShell parser passed. Newly located candidate weights remain disabled pending complete download and same-domain evaluation.
