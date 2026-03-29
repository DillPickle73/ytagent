---
phase: 06-approval-gate
plan: 02
subsystem: approval-gate
tags: [testing, agent-injection, orchestrator, feedback-loop, pytest]
dependency_graph:
  requires: [ytagent/approval/app.py, ytagent/approval/notify.py, ytagent/db/helpers.py, ytagent/db/schema.py, ytagent/db/state_machine.py]
  provides: [tests/test_approval.py]
  affects: [ytagent/agents/script.py, ytagent/agents/seo_thumbnail.py, ytagent/orchestrator.py]
tech_stack:
  added: []
  patterns: [rating context injection, rejection feedback loop, daemon thread Flask server]
key_files:
  created:
    - tests/test_approval.py
  modified:
    - ytagent/agents/script.py
    - ytagent/agents/seo_thumbnail.py
    - ytagent/orchestrator.py
    - tests/agents/test_script.py
    - tests/db/test_schema.py
decisions:
  - "Rating and rejection context appended to end of agent system prompts — preserves existing prompt structure, adds context only when data exists"
  - "Flask server runs as daemon thread — dies with parent process, no orphan risk"
  - "Existing test stubs updated with **kwargs to absorb new parameters without breaking"
metrics:
  duration: ~10 minutes
  completed_date: 2026-03-29
  tasks: 2
  files_created: 1
  files_modified: 5
---

# Phase 06 Plan 02: Tests, Agent Feedback Loop & Orchestrator Wiring Summary

**One-liner:** 15 comprehensive approval tests covering all 8 APPR requirements, historical rating and rejection feedback injection into ScriptAgent and SeoThumbnailAgent prompts, Flask server wired into orchestrator as daemon thread with PENDING_APPROVAL notification.

---

## Tasks Completed

| Task | Name | Commit | Key Files |
|------|------|--------|-----------|
| 1 | Comprehensive tests for all APPR requirements | 70811df | tests/test_approval.py |
| 2 | Agent context injection + orchestrator wiring | 741aa92 | script.py, seo_thumbnail.py, orchestrator.py |

---

## What Was Built

### Tests (Task 1)
- **15 pytest functions** covering all APPR-01 through APPR-08 requirements
- Queue view (empty state, with videos), review content verification, approve flow (with validation), reject flow (two requeue targets), discard flow, notification bell fallback, rating storage + query, rejection feedback storage + query
- Uses in-memory SQLite + Flask test client + monkeypatch.chdir for data file isolation

### Agent Feedback Loop (Task 2)
- **ScriptAgent** — `get_rating_averages()` injects rolling average scores into system prompt with "Focus on improving {lowest_dim}" guidance; `get_rejection_feedback()` injects previous rejection issues and reviewer notes for re-queued videos
- **SeoThumbnailAgent** — identical injection pattern for metadata/thumbnail generation
- Context sections only appear when data exists (no empty headers)

### Orchestrator Wiring (Task 2)
- **`start_approval_server()`** — creates Flask app, runs in daemon thread on configured port
- **Notification trigger** — `notify_approval_ready()` called when pipeline reaches PENDING_APPROVAL state
- Existing orchestrator tests unaffected (agents monkeypatched, never reach PENDING_APPROVAL)

---

## Deviations from Plan

- Fixed 2 existing test files (`test_script.py`, `test_schema.py`) that broke due to Wave 1's schema changes and new `_call_with_tools` parameters — added `**kwargs` to test stubs and updated expected table list.

---

## Verification Results

All checks passed:
- `pytest tests/test_approval.py` — 15 passed
- `pytest tests/test_orchestrator.py` — 6 passed
- `pytest tests/` — 128 passed, 0 failed
- All agent imports succeed without errors

---

## Known Stubs

None — all implementations are real with proper DB integration.

---

## Self-Check: PASSED

Files verified present:
- tests/test_approval.py — FOUND
- ytagent/agents/script.py (modified) — FOUND
- ytagent/agents/seo_thumbnail.py (modified) — FOUND
- ytagent/orchestrator.py (modified) — FOUND

Commits verified:
- 70811df — FOUND
- 741aa92 — FOUND
