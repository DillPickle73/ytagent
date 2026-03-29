---
phase: 6
slug: approval-gate
status: draft
nyquist_compliant: false
wave_0_complete: false
created: 2026-03-28
---

# Phase 6 — Validation Strategy

> Per-phase validation contract for feedback sampling during execution.

---

## Test Infrastructure

| Property | Value |
|----------|-------|
| **Framework** | pytest >= 8.0 |
| **Config file** | `pytest.ini` (exists — `testpaths = tests`, `pythonpath = .`) |
| **Quick run command** | `pytest tests/test_approval.py -x -q` |
| **Full suite command** | `pytest tests/ -x -q` |
| **Estimated runtime** | ~15 seconds |

---

## Sampling Rate

- **After every task commit:** Run `pytest tests/test_approval.py -x -q`
- **After every plan wave:** Run `pytest tests/ -x -q`
- **Before `/gsd:verify-work`:** Full suite must be green
- **Max feedback latency:** 15 seconds

---

## Per-Task Verification Map

| Task ID | Plan | Wave | Requirement | Test Type | Automated Command | File Exists | Status |
|---------|------|------|-------------|-----------|-------------------|-------------|--------|
| 06-01-01 | 01 | 1 | APPR-01 | unit | `pytest tests/test_approval.py::test_queue_view -x` | Wave 0 | pending |
| 06-01-02 | 01 | 1 | APPR-02 | unit | `pytest tests/test_approval.py::test_review_view_content -x` | Wave 0 | pending |
| 06-01-03 | 01 | 1 | APPR-03 | unit | `pytest tests/test_approval.py::test_approve_flow -x` | Wave 0 | pending |
| 06-01-04 | 01 | 1 | APPR-04 | unit | `pytest tests/test_approval.py::test_reject_flow -x` | Wave 0 | pending |
| 06-01-05 | 01 | 1 | APPR-05 | unit | `pytest tests/test_approval.py::test_discard_flow -x` | Wave 0 | pending |
| 06-01-06 | 01 | 1 | APPR-06 | unit | `pytest tests/test_approval.py::test_notification_bell_fallback -x` | Wave 0 | pending |
| 06-01-07 | 01 | 1 | APPR-07 | unit | `pytest tests/test_approval.py::test_approve_requires_ratings -x` | Wave 0 | pending |
| 06-01-08 | 01 | 1 | APPR-08 | unit | `pytest tests/test_approval.py::test_ratings_stored_and_queried -x` | Wave 0 | pending |

*Status: pending / green / red / flaky*

---

## Wave 0 Requirements

- [ ] `tests/test_approval.py` — stubs for all 8 APPR requirements
- [ ] `ytagent/approval/templates/base.html` — Jinja2 base layout
- [ ] `ytagent/approval/templates/queue.html` — queue view template
- [ ] `ytagent/approval/templates/review.html` — review view template
- [ ] Flask install confirmed: `pip install flask>=3.0`

---

## Manual-Only Verifications

| Behavior | Requirement | Why Manual | Test Instructions |
|----------|-------------|------------|-------------------|
| Video plays with seeking in browser | APPR-02 | Browser video player behavior | Start Flask, open review page, verify video loads and seeking works |
| Desktop notification appears | APPR-06 | OS-level popup requires desktop | Run notification function, verify plyer popup or terminal bell |
| Thumbnail renders at readable size | APPR-02 | Visual quality check | Open review page, verify thumbnail is visible and clear |

---

## Validation Sign-Off

- [ ] All tasks have `<automated>` verify or Wave 0 dependencies
- [ ] Sampling continuity: no 3 consecutive tasks without automated verify
- [ ] Wave 0 covers all MISSING references
- [ ] No watch-mode flags
- [ ] Feedback latency < 15s
- [ ] `nyquist_compliant: true` set in frontmatter

**Approval:** pending
