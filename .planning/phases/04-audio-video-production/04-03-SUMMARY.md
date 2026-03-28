---
phase: 04-audio-video-production
plan: 03
subsystem: production-tests-and-wiring
tags: [testing, orchestrator, production-agent, mock-mode]
dependency_graph:
  requires: [04-01, 04-02]
  provides: [production-test-coverage, orchestrator-production-wiring]
  affects: [ytagent/orchestrator.py, tests/test_production.py]
tech_stack:
  added: []
  patterns: [monkeypatch-agent-stub, in-memory-db-tests, fk-tiebreaker-ordering]
key_files:
  created:
    - tests/test_production.py
  modified:
    - ytagent/orchestrator.py
    - ytagent/agents/production.py
    - tests/test_orchestrator.py
decisions:
  - visual_log ORDER BY uses ts DESC, id DESC tiebreaker for same-second inserts in tests
  - Existing orchestrator tests require ProductionAgent.produce monkeypatched now that it is wired
metrics:
  duration: 5 minutes
  completed: 2026-03-28T03:53:52Z
  tasks_completed: 2
  files_modified: 4
---

# Phase 4 Plan 3: Unit Tests and Orchestrator Wiring Summary

**One-liner:** 16 mock-mode unit tests cover all AUDO/VIDP requirements; ProductionAgent wired into orchestrator at SCRIPTED->PRODUCED via `elif agent_name == "production"` dispatch block.

## Tasks Completed

| Task | Name | Commit | Key Files |
|------|------|--------|-----------|
| 1 | Unit tests for all Phase 4 requirements | a9034b8 | tests/test_production.py (created, 16 tests) |
| 2 | Wire ProductionAgent into Orchestrator | 3b4e1f4 | ytagent/orchestrator.py, tests/test_orchestrator.py |

## Verification Results

```
tests/test_production.py - 16 passed
tests/test_orchestrator.py - 6 passed
Total: 22 passed
```

## Requirements Covered

| Requirement | Test Function |
|-------------|---------------|
| AUDO-01 | test_generate_audio_mock_returns_dict |
| AUDO-02 | test_generate_captions_mock_returns_word_timings |
| AUDO-03 | test_generate_audio_validates_output |
| VIDP-04 | test_classify_template_data_viz, test_classify_template_ken_burns, test_classify_template_gradient_text, test_classify_template_abstract_fallback, test_generate_pillow_fallback_creates_image |
| VIDP-05 | test_flux_still_returns_none_without_token, test_make_scene_visual_returns_dict |
| VIDP-06 | test_classify_template_rotation_vidp06, test_visual_log_tracks_template |
| VIDP-01/08 | test_produce_mock_returns_fixture |
| D-10 | test_build_flux_prompt |
| D-01/D-03/D-07/D-15 | test_config_defaults |
| Integration | test_orchestrator_production_wiring |

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] Fixed visual_log ORDER BY tiebreaker for same-second inserts**
- **Found during:** Task 1 (test_visual_log_tracks_template failure)
- **Issue:** `_get_last_template_type` used `ORDER BY ts DESC LIMIT 1` — in tests, two inserts happened within the same second, so the wrong row was returned
- **Fix:** Changed query to `ORDER BY ts DESC, id DESC LIMIT 1` in `ytagent/agents/production.py`
- **Files modified:** ytagent/agents/production.py (line 197)
- **Commit:** a9034b8

**2. [Rule 1 - Bug] Updated test_orchestrator.py to monkeypatch ProductionAgent.produce**
- **Found during:** Task 2 (existing orchestrator tests failed after wiring ProductionAgent)
- **Issue:** Existing tests monkeypatched ScriptAgent.generate but not ProductionAgent.produce. Once wired, produce() tried to find script files that don't exist in the test environment
- **Fix:** Added `_MOCK_PRODUCE_RESULT` stub and monkeypatched `ProductionAgent.produce` in 4 existing orchestrator tests
- **Files modified:** tests/test_orchestrator.py
- **Commit:** 3b4e1f4

## Deferred Items

- **Pre-existing:** `tests/db/test_schema.py::test_init_db_creates_all_tables` fails because it does not include `visual_log` in its expected tables list. This was broken before this plan (introduced in Phase 4 Plan 1 when visual_log was added to schema). Logged to deferred-items.md.

## Self-Check: PASSED

- tests/test_production.py: FOUND
- ytagent/orchestrator.py: FOUND (contains ProductionAgent import and elif dispatch)
- Commit a9034b8: FOUND
- Commit 3b4e1f4: FOUND
