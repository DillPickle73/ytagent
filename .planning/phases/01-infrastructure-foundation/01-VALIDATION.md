---
phase: 1
slug: infrastructure-foundation
status: draft
nyquist_compliant: false
wave_0_complete: false
created: 2026-03-24
---

# Phase 1 — Validation Strategy

> Per-phase validation contract for feedback sampling during execution.

---

## Test Infrastructure

| Property | Value |
|----------|-------|
| **Framework** | pytest (not installed — Wave 0 installs) |
| **Config file** | `pytest.ini` (Wave 0 creates) |
| **Quick run command** | `pytest tests/ -x -q` |
| **Full suite command** | `pytest tests/ -v` |
| **Estimated runtime** | ~5 seconds |

---

## Sampling Rate

- **After every task commit:** Run `pytest tests/ -x -q`
- **After every plan wave:** Run `pytest tests/ -v`
- **Before `/gsd:verify-work`:** Full suite must be green
- **Max feedback latency:** 10 seconds

---

## Per-Task Verification Map

| Task ID | Plan | Wave | Requirement | Test Type | Automated Command | File Exists | Status |
|---------|------|------|-------------|-----------|-------------------|-------------|--------|
| 01-01-01 | 01 | 0 | INFRA-01 | unit | `pytest tests/test_startup.py::test_version_check -x` | ❌ W0 | ⬜ pending |
| 01-01-02 | 01 | 0 | INFRA-01 | unit | `pytest tests/test_startup.py::test_system_warnings -x` | ❌ W0 | ⬜ pending |
| 01-01-03 | 01 | 0 | INFRA-02 | unit | `pytest tests/config/test_loader.py -x` | ❌ W0 | ⬜ pending |
| 01-01-04 | 01 | 0 | INFRA-02 | unit | `pytest tests/config/test_loader.py::test_invalid_config -x` | ❌ W0 | ⬜ pending |
| 01-01-05 | 01 | 0 | INFRA-03 | unit | `pytest tests/db/test_schema.py -x` | ❌ W0 | ⬜ pending |
| 01-02-01 | 02 | 1 | INFRA-04 | unit | `pytest tests/db/test_state_machine.py::test_full_chain -x` | ❌ W0 | ⬜ pending |
| 01-02-02 | 02 | 1 | INFRA-04 | unit | `pytest tests/db/test_state_machine.py::test_invalid_transition_raises -x` | ❌ W0 | ⬜ pending |
| 01-02-03 | 02 | 1 | INFRA-05 | unit | `pytest tests/db/test_state_machine.py::test_failed_states -x` | ❌ W0 | ⬜ pending |
| 01-03-01 | 03 | 1 | INFRA-06 | unit | `pytest tests/agents/test_base.py::test_mock_call -x` | ❌ W0 | ⬜ pending |
| 01-03-02 | 03 | 1 | INFRA-07 | unit | `pytest tests/agents/test_base.py::test_retry_logic -x` | ❌ W0 | ⬜ pending |
| 01-03-03 | 03 | 1 | INFRA-08 | unit | `pytest tests/agents/test_base.py::test_log_file_created -x` | ❌ W0 | ⬜ pending |
| 01-03-04 | 03 | 1 | INFRA-09 | unit | `pytest tests/agents/test_base.py::test_cost_log -x` | ❌ W0 | ⬜ pending |
| 01-03-05 | 03 | 1 | INFRA-10 | unit | `pytest tests/db/test_quota_tracker.py::test_can_afford -x` | ❌ W0 | ⬜ pending |
| 01-03-06 | 03 | 1 | INFRA-10 | unit | `pytest tests/db/test_quota_tracker.py::test_daily_reset -x` | ❌ W0 | ⬜ pending |
| 01-03-07 | 03 | 1 | INFRA-13 | unit | `pytest tests/db/test_schema.py::test_channel_id_columns -x` | ❌ W0 | ⬜ pending |
| 01-03-08 | 03 | 1 | INFRA-14 | unit | `pytest tests/agents/test_base.py::test_channel_isolation -x` | ❌ W0 | ⬜ pending |
| 01-03-09 | 03 | 1 | INFRA-15 | unit | `pytest tests/tools/test_filesystem.py -x` | ❌ W0 | ⬜ pending |
| 01-04-01 | 03 | 2 | INFRA-11 | unit | `pytest tests/test_orchestrator.py::test_pause_at_approval -x` | ❌ W0 | ⬜ pending |
| 01-04-02 | 03 | 2 | INFRA-16 | integration | `pytest tests/test_multi_channel.py -x` | ❌ W0 | ⬜ pending |

*Status: ⬜ pending · ✅ green · ❌ red · ⚠️ flaky*

---

## Wave 0 Requirements

- [ ] `pip install loguru pytest flask "APScheduler>=3.10,<4.0"` — install missing deps
- [ ] `pytest.ini` — framework config (rootdir, testpaths)
- [ ] `tests/__init__.py` — make tests a package
- [ ] `tests/conftest.py` — shared fixtures: `conn` (tmp_path DB), `channel_id` constant, `monkeypatch ANTHROPIC_API_KEY`
- [ ] `tests/test_startup.py` — INFRA-01
- [ ] `tests/config/__init__.py` + `tests/config/test_loader.py` — INFRA-02
- [ ] `tests/db/__init__.py` + `tests/db/test_schema.py` — INFRA-03, INFRA-13
- [ ] `tests/db/test_state_machine.py` — INFRA-04, INFRA-05
- [ ] `tests/db/test_quota_tracker.py` — INFRA-10
- [ ] `tests/agents/__init__.py` + `tests/agents/test_base.py` — INFRA-06, INFRA-07, INFRA-08, INFRA-09, INFRA-14
- [ ] `tests/test_orchestrator.py` — INFRA-11
- [ ] `tests/tools/__init__.py` + `tests/tools/test_filesystem.py` — INFRA-15
- [ ] `tests/test_multi_channel.py` — INFRA-16
- [ ] `ytagent/agents/fixtures/base_fixture.json` — mock response fixture

---

## Manual-Only Verifications

| Behavior | Requirement | Why Manual | Test Instructions |
|----------|-------------|------------|-------------------|
| espeak-ng warning displays correctly | INFRA-01 | Depends on missing system binary | Run `python -m ytagent` and confirm warning appears (not crash) |

---

## Validation Sign-Off

- [ ] All tasks have `<automated>` verify or Wave 0 dependencies
- [ ] Sampling continuity: no 3 consecutive tasks without automated verify
- [ ] Wave 0 covers all MISSING references
- [ ] No watch-mode flags
- [ ] Feedback latency < 10s
- [ ] `nyquist_compliant: true` set in frontmatter

**Approval:** pending
