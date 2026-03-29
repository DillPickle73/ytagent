---
phase: 06-approval-gate
plan: 01
subsystem: approval-gate
tags: [flask, jinja2, sqlite, approval-ui, state-machine]
dependency_graph:
  requires: [ytagent/db/schema.py, ytagent/db/state_machine.py, ytagent/config/models.py]
  provides: [ytagent/approval/app.py, ytagent/approval/notify.py, ytagent/db/helpers.py]
  affects: [ytagent/db/schema.py, ytagent/db/state_machine.py]
tech_stack:
  added: [flask>=3.0]
  patterns: [Flask application factory, Jinja2 templates, byte-range HTTP 206, lazy plyer import]
key_files:
  created:
    - ytagent/approval/app.py
    - ytagent/approval/notify.py
    - ytagent/approval/templates/base.html
    - ytagent/approval/templates/queue.html
    - ytagent/approval/templates/review.html
    - ytagent/db/helpers.py
  modified:
    - ytagent/db/schema.py
    - ytagent/db/state_machine.py
decisions:
  - "Flask application factory pattern (create_app) used to accept pre-built DB connection — avoids global state and simplifies testing"
  - "REJECTED -> SCRIPTED/PRODUCED transitions added to state machine (D-05 requirement for re-queue to any earlier stage)"
  - "Three separate form elements for approve/reject/discard flows — clean POST semantics, no hidden field hackery"
  - "Minimal inline JS only for UI toggles (reject panel, discard confirm) — no external JS, matches zero-CDN constraint"
metrics:
  duration: ~15 minutes
  completed_date: 2026-03-29
  tasks: 2
  files_created: 6
  files_modified: 2
---

# Phase 06 Plan 01: Approval Gate — Flask App and DB Extensions Summary

**One-liner:** Flask approval gate with dark-theme Jinja2 UI, six routes (queue/review/approve/reject/discard/media), byte-range video serving, DB schema extensions for ratings and rejection feedback tables, and state machine extended for REJECTED->SCRIPTED/PRODUCED re-queue paths.

---

## Tasks Completed

| Task | Name | Commit | Key Files |
|------|------|--------|-----------|
| 1 | DB schema extensions, state machine fix, query helpers | c64fd10 | schema.py, state_machine.py, helpers.py |
| 2 | Flask app, templates, byte-range media, notify helper | 3cdcec9 | app.py, notify.py, base/queue/review.html |

---

## What Was Built

### DB Layer (Task 1)
- **video_ratings table** — stores per-video hook/retention/uniqueness ratings (1-10) with channel_id and timestamp
- **rejection_feedback table** — stores requeue_to stage, JSON issue tags, freetext per rejection
- **selected_title column** added to videos table for APPR-03 requirement
- **REJECTED transitions** extended to include SCRIPTED and PRODUCED (was QUEUED-only)
- **helpers.py** — `get_rating_averages()` rolling SQL AVG over last N ratings; `get_rejection_feedback()` fetches most recent feedback per video; both return None on empty

### Flask App (Task 2)
- **`create_app(conn, config)`** factory — accepts pre-built sqlite3.Connection
- **GET /** — queue view listing PENDING_APPROVAL videos ordered by updated_at ASC
- **GET /review/\<id\>** — loads metadata JSON, script JSON, builds media paths, renders review.html
- **POST /approve/\<id\>** — validates title selected + all 3 ratings, inserts video_ratings row, updates selected_title, persists edited description to metadata JSON, advances to APPROVED
- **POST /reject/\<id\>** — validates requeue_to target, stores rejection_feedback, double-advances state: PENDING_APPROVAL -> REJECTED -> target
- **POST /discard/\<id\>** — advances to DISCARDED
- **GET /media/\<path\>** — path traversal guard, byte-range HTTP 206 for .mp4 files, send_file fallback for images
- **notify_approval_ready()** — terminal bell always fires; plyer lazy-imported with exception suppression

### Templates (Task 2)
All templates follow UI-SPEC exactly:
- Dark theme (#1a1a1a background, #2a2a2a cards, #22c55e accent)
- Two font weights only (400/600)
- Spacing scale: xs=4px, sm=8px, md=16px, lg=24px, xl=32px
- Sticky action bar with min-height 44px touch targets
- Review page: video player, title radios (display 28px/600), description textarea, thumbnail, collapsible script, 3 rating selects, reject panel (hidden until clicked), discard confirmation (inline, no modal), three separate forms

---

## Deviations from Plan

None — plan executed exactly as written.

---

## Verification Results

All checks passed:
- `from ytagent.approval.app import create_app` — OK
- `from ytagent.approval.notify import notify_approval_ready` — OK
- `from ytagent.db.helpers import get_rating_averages, get_rejection_feedback` — OK
- `init_db(':memory:')` creates video_ratings and rejection_feedback tables with correct columns
- `TRANSITIONS[PipelineState.REJECTED]` includes SCRIPTED and PRODUCED
- `GET /` returns HTTP 200 with queue listing

---

## Known Stubs

None — all routes are fully implemented with real DB reads/writes and state transitions.

---

## Self-Check: PASSED

Files verified present:
- ytagent/approval/app.py — FOUND
- ytagent/approval/notify.py — FOUND
- ytagent/approval/templates/base.html — FOUND
- ytagent/approval/templates/queue.html — FOUND
- ytagent/approval/templates/review.html — FOUND
- ytagent/db/helpers.py — FOUND

Commits verified:
- c64fd10 — FOUND
- 3cdcec9 — FOUND
