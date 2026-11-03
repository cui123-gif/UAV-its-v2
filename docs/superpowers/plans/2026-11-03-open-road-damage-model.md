# Open Road Damage Model Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Connect a checksum-pinned MIT YOLO11n road-damage model to the existing image and video inspection pipeline so real detections flow from ONNX Runtime into persisted frontend-visible disease frames.

**Architecture:** Keep the existing backend → ai-service boundary. Extract deterministic preprocessing/postprocessing into a focused inference module, make model acquisition explicit and reproducible, extend the backend taxonomy with four concrete pavement diseases, and surface the human-review limitation in the existing video UI.

**Tech Stack:** Python 3.13, FastAPI, NumPy, OpenCV, ONNX Runtime, pytest, Vue 3, Vitest

**Spec:** `docs/superpowers/specs/2026-11-03-open-road-damage-model-design.md`

## Global Constraints

- Use the model from `VivekVagale/road-hazard` gh-pages commit `51d35397be11a3bf0ff9c11270540a424f418647`.
- Expected model size is `10607022` bytes and SHA-256 is `A93A8E1735AAF6CD502D13BE54684B6335EB8CCA1EEC270D053E43550531E1F9`.
- Store the runtime file at `weights/uav_its.onnx`; do not commit model binaries.
- Never auto-download a model at service startup and never fall back to random or COCO detections.
- Preserve the existing `/detect` response contract and normalized `[x, y, w, h]` boxes.
- All model results remain decision support and require human review.

## Review Focus

- A `[1, 8, 8400]` output must be transposed correctly; test the exact shape and class-score columns.
- Portrait and wide frames must map boxes back through letterbox padding; test both axes and boundary clipping.
- Overlapping boxes from different disease classes must survive class-aware NMS; same-class duplicates must be suppressed.
- A corrupt or silently replaced download must never replace a valid existing model; test checksum failure and atomic destination behavior.
- Unknown or malformed output layouts must fail explicitly instead of returning a false empty result; test the exception contract.

---

### Task 1: Deterministic YOLO11 inference contract

**Files:**
- Create: `ai-service/inference.py`
- Create: `ai-service/tests/test_inference.py`
- Create: `ai-service/tests/__init__.py`
- Create: `ai-service/tests/conftest.py`
- Modify: `ai-service/requirements.txt`

**Interfaces:**
- Produces: `letterbox(frame: np.ndarray, size: int) -> tuple[np.ndarray, LetterboxMeta]`
- Produces: `decode_yolo_output(output: np.ndarray, meta: LetterboxMeta, classes: list[str], conf: float, iou: float) -> list[dict]`
- Produces: `UnsupportedOutputLayout(ValueError)` for malformed model results.

- [ ] **Step 1: Write failing preprocessing tests**

Add tests proving `letterbox` returns a float32 RGB NCHW tensor, preserves aspect ratio for wide and portrait images, and reports exact scale/padding metadata.

- [ ] **Step 2: Run the preprocessing tests and verify RED**

Run: `cd ai-service; .\.venv\Scripts\python.exe -m pytest tests/test_inference.py -q`
Expected: FAIL because `inference` does not exist.

- [ ] **Step 3: Implement preprocessing minimally**

Create the immutable `LetterboxMeta` dataclass and `letterbox`; use centered padding value 114 and `cv2.INTER_LINEAR`.

- [ ] **Step 4: Write failing postprocessing tests**

Cover `[1, 8, 8400]`, `[1, N, 8]`, coordinate reversal on both padding axes, clipping, same-class suppression, different-class preservation, and `UnsupportedOutputLayout`.

- [ ] **Step 5: Run postprocessing tests and verify RED**

Run the same targeted pytest command; expected failures must identify missing decoding behavior.

- [ ] **Step 6: Implement decoding and class-aware NMS**

Map indices to `longitudinal_crack`, `transverse_crack`, `alligator_crack`, `pothole`; return confidence, category `B`, normalized box, and normalized area.

- [ ] **Step 7: Run the AI inference tests and verify GREEN**

Run: `cd ai-service; .\.venv\Scripts\python.exe -m pytest tests/test_inference.py -q`
Expected: all inference tests pass.

- [ ] **Step 8: Commit**

Commit message: `feat: add robust YOLO road damage decoding`

### Task 2: Reproducible model acquisition and provenance

**Files:**
- Create: `ai-service/download_model.py`
- Create: `ai-service/tests/test_download_model.py`
- Create: `docs/model-attribution.md`
- Modify: `README.md`

**Interfaces:**
- Produces: `download_model(destination: Path, opener: Callable = urlopen) -> Path`
- Uses fixed source URL, byte length, and SHA-256 from Global Constraints.

- [ ] **Step 1: Write failing download tests**

Test successful atomic installation, checksum mismatch cleanup, preservation of an existing valid destination on failure, and idempotent no-download behavior for an already valid file.

- [ ] **Step 2: Run tests and verify RED**

Run: `cd ai-service; .\.venv\Scripts\python.exe -m pytest tests/test_download_model.py -q`
Expected: FAIL because `download_model` does not exist.

- [ ] **Step 3: Implement the standard-library downloader**

Use a sibling `.part` file, streaming SHA-256, exact byte-count validation, `Path.replace`, and a CLI defaulting to `../weights/uav_its.onnx` relative to `ai-service`.

- [ ] **Step 4: Document source and limitations**

Record upstream repository, pinned commit, model URL, MIT license, RDD2022 India provenance, published metrics, car-view limitation, required human review, checksum, and download command.

- [ ] **Step 5: Run download tests and verify GREEN**

Run the targeted test command; expected all pass.

- [ ] **Step 6: Commit**

Commit message: `feat: add verified demo model installer`

### Task 3: AI service integration and truthful health metadata

**Files:**
- Modify: `ai-service/app.py`
- Create: `ai-service/tests/test_app.py`

**Interfaces:**
- Consumes: `letterbox` and `decode_yolo_output` from Task 1.
- Produces: unchanged `POST /detect` JSON shape.
- Produces: `/health` fields `model_source`, `model_license`, `output_layout`, `classes`, and actual ONNX input shape.

- [ ] **Step 1: Write failing app contract tests**

Inject a fake ONNX session and assert `/detect` passes an NCHW tensor, decodes a known detection, and returns normalized boxes; assert health metadata and explicit 503 behavior when no model is loaded.

- [ ] **Step 2: Run tests and verify RED**

Run: `cd ai-service; .\.venv\Scripts\python.exe -m pytest tests/test_app.py -q`
Expected: FAIL because current app uses direct square resize and the legacy decoder.

- [ ] **Step 3: Replace legacy preprocessing/postprocessing**

Keep session loading in `app.py`, delegate image transformation and decoding to Task 1, derive input size from a static square ONNX input when available, and translate `UnsupportedOutputLayout` into HTTP 503 with a precise reason.

- [ ] **Step 4: Run all AI service tests and verify GREEN**

Run: `cd ai-service; .\.venv\Scripts\python.exe -m pytest tests -q`
Expected: all pass.

- [ ] **Step 5: Commit**

Commit message: `feat: run road damage ONNX model in AI service`

### Task 4: Concrete pavement disease taxonomy

**Files:**
- Modify: `backend/app/core/constants.py`
- Modify: `backend/app/models/inspection.py`
- Create: `backend/tests/test_road_damage_taxonomy.py`

**Interfaces:**
- Produces category keys `B04` through `B07` for the four canonical model classes.
- Produces `Detection.to_dict(...)["cls_name"]` from the central category dictionary.

- [ ] **Step 1: Write failing taxonomy tests**

Assert each canonical class has the required Chinese name, B category, base level II/II/III/III, and serialized `cls_name`.

- [ ] **Step 2: Run tests and verify RED**

Run: `backend\.venv\Scripts\python.exe -m pytest backend/tests/test_road_damage_taxonomy.py -q`
Expected: FAIL because the four concrete classes are absent.

- [ ] **Step 3: Extend the central taxonomy and serialization**

Add the four categories without changing `surface_damage`; compute names from the central dictionary so APIs and frontend do not hardcode translations.

- [ ] **Step 4: Run targeted and full backend tests**

Run targeted test, then `backend\.venv\Scripts\python.exe -m pytest backend/tests -q`.
Expected: all pass.

- [ ] **Step 5: Commit**

Commit message: `feat: add specific pavement disease classes`

### Task 5: Frontend review boundary and concrete labels

**Files:**
- Modify: `frontend/src/components/video/DetectionFrameCard.vue`
- Modify: `frontend/src/views/video/VideoInspectionView.vue`
- Modify: `frontend/src/views/video/VideoInspectionView.test.js`

**Interfaces:**
- Consumes: detection `cls_name` from Task 4, falling back to `cls` for historical rows.

- [ ] **Step 1: Write failing UI tests**

Assert frame labels prefer `cls_name` and the page visibly states “初版演示模型，结果须人工复核”.

- [ ] **Step 2: Run tests and verify RED**

Run: `npm test -- --run src/views/video/VideoInspectionView.test.js`
Expected: FAIL on missing label/disclaimer.

- [ ] **Step 3: Implement the minimal UI changes**

Render the concrete Chinese name and add a compact non-blocking model-boundary notice near the upload workflow.

- [ ] **Step 4: Run targeted and full frontend tests**

Run targeted test, then `npm test -- --run` and `npm run build`.
Expected: all tests and build pass.

- [ ] **Step 5: Commit**

Commit message: `feat: label demo model results for review`

### Task 6: Install the real model and perform end-to-end verification

**Files:**
- Runtime only: `weights/uav_its.onnx` (ignored)
- Runtime only: a temporary upstream sample image/video (ignored and removed after verification)

**Interfaces:**
- Consumes: downloader from Task 2, AI service from Task 3, backend pipeline from Task 4, UI from Task 5.

- [ ] **Step 1: Download and verify the pinned model**

Run: `ai-service\.venv\Scripts\python.exe ai-service\download_model.py`
Expected: destination, byte size, and verified SHA-256 are printed; file is ignored by Git.

- [ ] **Step 2: Run a real AI-service smoke test**

Start the service, assert `/health` reports `model_loaded=true`, download an upstream public sample image, call `/detect`, and validate every returned class, confidence, and normalized box. A legitimate zero-result response is recorded as zero, never converted into fake detections.

- [ ] **Step 3: Run backend image and video integration smoke**

Authenticate as `operator01`, upload a real image and a short video built from the public sample, poll video status to completion, and verify any detections/frames persisted by the real model are returned through existing APIs.

- [ ] **Step 4: Run complete regression gates**

Run AI tests, backend tests, frontend tests, frontend build, `docker compose config --quiet`, and `git diff --check`.
Expected: every command succeeds.

- [ ] **Step 5: Document measured smoke results**

Update `README.md` with the actual model-loaded status, detected/zero-result behavior, and exact commands; do not claim accuracy beyond upstream metrics.

- [ ] **Step 6: Commit**

Commit message: `docs: record real road model integration results`
