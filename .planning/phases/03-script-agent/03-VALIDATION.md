---
phase: 3
slug: script-agent
status: draft
nyquist_compliant: false
wave_0_complete: false
created: 2026-03-25
---

# Phase 3 — Validation Strategy

> Per-phase validation contract for feedback sampling during execution.

---

## Test Infrastructure

| Property | Value |
|----------|-------|
| **Framework** | pytest 9.0.2 |
| **Config file** | existing pytest config |
| **Quick run command** | `python -m pytest tests/agents/test_script.py -q` |
| **Full suite command** | `python -m pytest tests/ -q` |
| **Estimated runtime** | ~5 seconds |

---

## Sampling Rate

- **After every task commit:** Run `python -m pytest tests/agents/test_script.py -q`
- **After every plan wave:** Run `python -m pytest tests/ -q`
- **Before `/gsd:verify-work`:** Full suite must be green
- **Max feedback latency:** 5 seconds

---

## Per-Task Verification Map

| Task ID | Plan | Wave | Requirement | Test Type | Automated Command | File Exists | Status |
|---------|------|------|-------------|-----------|-------------------|-------------|--------|
| 03-01-01 | 01 | 1 | SCRP-01 | unit | `pytest tests/agents/test_script.py::test_word_count_rejected -x` | ❌ W0 | ⬜ pending |
| 03-01-02 | 01 | 1 | SCRP-01 | unit | `pytest tests/agents/test_script.py::test_reads_top_topic -x` | ❌ W0 | ⬜ pending |
| 03-01-03 | 01 | 1 | SCRP-02 | unit | `pytest tests/agents/test_script.py::test_hook_style_valid -x` | ❌ W0 | ⬜ pending |
| 03-01-04 | 01 | 1 | SCRP-03 | unit | `pytest tests/agents/test_script.py::test_narrative_arc_valid -x` | ❌ W0 | ⬜ pending |
| 03-01-05 | 01 | 1 | SCRP-04 | unit | `pytest tests/agents/test_script.py::test_cta_present -x` | ❌ W0 | ⬜ pending |
| 03-01-06 | 01 | 1 | SCRP-05 | unit | `pytest tests/agents/test_script.py::test_combo_reuse_rejected -x` | ❌ W0 | ⬜ pending |
| 03-01-07 | 01 | 1 | SCRP-06 | unit | `pytest tests/agents/test_script.py::test_structure_log_written -x` | ❌ W0 | ⬜ pending |
| 03-01-08 | 01 | 1 | SCRP-07 | unit | `pytest tests/agents/test_script.py::test_script_file_written -x` | ❌ W0 | ⬜ pending |
| 03-01-09 | 01 | 1 | SCRP-08 | unit | `pytest tests/agents/test_script.py::test_definition_rejected -x` | ❌ W0 | ⬜ pending |
| 03-01-10 | 01 | 1 | SCRP-08 | unit | `pytest tests/agents/test_script.py::test_no_tension_rejected -x` | ❌ W0 | ⬜ pending |
| 03-01-11 | 01 | 1 | SCRP-08 | unit | `pytest tests/agents/test_script.py::test_three_failures_marks_failed -x` | ❌ W0 | ⬜ pending |
| 03-01-12 | 01 | 1 | SCRP-08 | unit | `pytest tests/agents/test_script.py::test_rejection_logged -x` | ❌ W0 | ⬜ pending |
| 03-01-13 | 01 | 1 | All | unit | `pytest tests/agents/test_script.py::test_mock_mode -x` | ❌ W0 | ⬜ pending |
| 03-02-01 | 02 | 2 | All | integration | `pytest tests/test_orchestrator.py -x` | ✅ (modify) | ⬜ pending |

*Status: ⬜ pending · ✅ green · ❌ red · ⚠️ flaky*

---

## Wave 0 Requirements

- [ ] `tests/agents/test_script.py` — all SCRP-* requirement stubs (new file)
- [ ] `ytagent/agents/fixtures/script_fixture.json` — mock fixture for ScriptAgent
- [ ] `ytagent/agents/script.py` — ScriptAgent module (new file)

*Existing infrastructure covers shared fixtures — conftest.py with `conn` and `channel_id` fixtures already present.*

---

## Manual-Only Verifications

*All phase behaviors have automated verification.*

---

## Validation Sign-Off

- [ ] All tasks have `<automated>` verify or Wave 0 dependencies
- [ ] Sampling continuity: no 3 consecutive tasks without automated verify
- [ ] Wave 0 covers all MISSING references
- [ ] No watch-mode flags
- [ ] Feedback latency < 5s
- [ ] `nyquist_compliant: true` set in frontmatter

**Approval:** pending
