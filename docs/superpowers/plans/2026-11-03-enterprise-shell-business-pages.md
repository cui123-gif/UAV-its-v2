# Enterprise Shell and Business Pages Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Make the existing Vue business system usable across navigation, AI, task, route and shared data pages.

**Architecture:** Extend the existing layout and assistant; repair shared CRUD behavior at its source, then verify every role page against its API. Keep backend contracts and real data.

**Tech Stack:** Vue 3, Element Plus, Vitest, FastAPI.

**Spec:** `docs/superpowers/specs/2026-11-03-enterprise-shell-ai-visibility-design.md`

## Global Constraints

- Preserve five-role RBAC and backend authority.
- Do not fabricate business records or model output.
- Keep existing JavaScript SFC and dark UAV branding.

## Review Focus

- Empty and invalid forms must not submit.
- Route filter must send `road_id` supported by backend.
- Async failures must not leave blank pages or unhandled promises.
- AI remains visible when its model is unconfigured.
- Narrow layouts must allow navigation without horizontal page overflow.

---

### Task 1: Shared CRUD and route workflow

**Files:** `frontend/src/components/CrudTable.vue`, `frontend/src/views/route/RouteList.vue`, `frontend/src/views/task/TaskList.vue`, corresponding Vitest tests.

- [ ] Write tests for required fields, numeric payloads, error/retry states and road filter; run to verify failure.
- [ ] Implement form validation, safe load/save/delete, and filter params; run focused tests.
- [ ] Verify task dependencies and task creation failure behavior.

### Task 2: Enterprise navigation and AI visibility

**Files:** `frontend/src/layouts/MainLayout.vue`, `frontend/src/components/assistant/AiAssistant.vue`, `frontend/src/styles/index.css`, corresponding Vitest tests.

- [ ] Write tests for top AI entry, search, breadcrumb, tabs and mobile menu; run to verify failure.
- [ ] Implement navigation and shared AI state; run focused tests.
- [ ] Inspect desktop and narrow browser layout.

### Task 3: Business page audit and verification

**Files:** business views and API tests as defects require.

- [ ] Walk each role accessible business page, trace failures to API or UI and reproduce in a test.
- [ ] Fix confirmed faults at source, then run full frontend and backend tests and frontend build.
- [ ] Recheck live workflows at `http://127.0.0.1:5173/`.
