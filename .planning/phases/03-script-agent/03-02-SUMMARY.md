---
phase: 03-script-agent
plan: "02"
subsystem: script-agent
tags: [script, tests, unit-tests, validation, pytest, mock-mode]
dependency_graph:
  requires: [ytagent/agents/script.py, ytagent/agents/fixtures/script_fixture.json, tests/conftest.py]
  provides: [tests/agents/test_script.py]
  affects: [CI green gate, Phase 03 plan 03 orchestrator wiring]
tech_stack:
  added: []
  patterns: [monkeypatch instance methods, explicit ts rows for deterministic ORDER BY, autouse cleanup fixture]
key_files:
  created:
    - tests/agents/test_script.py
  modified: []
decisions:
  - "test_word_count_rejected uses 'shocking' prefix on long narration to pass no_tension check before reaching word_count_exceeded rule"
  - "test_get_recent_combos uses explicit ISO ts values in INSERT to make ORDER BY ts DESC deterministic across same-second inserts"
  - "test_rejection_logged uses logger.add() sink capture instead of caplog (loguru does not integrate with pytest caplog by default)"
metrics:
  duration: "~5 minutes"
  completed: "2026-03-26"
  tasks_completed: 1
  files_created: 1
---

# Phase 3 Plan 2: ScriptAgent Unit Tests Summary

**One-liner:** 15 pytest unit tests covering all SCRP-01 through SCRP-08 requirements with no network I/O, monkeypatched API calls, and in-memory SQLite isolation.

## Tasks Completed

| Task | Name | Commit | Files |
|------|------|--------|-------|
| 1 | Create unit tests for ScriptAgent validation rules and rejection logic | 6b61c2a | tests/agents/test_script.py |

## What Was Built

### tests/agents/test_script.py

15 test functions covering every SCRP requirement:

| Test | Requirement | What it validates |
|------|-------------|-------------------|
| test_mock_mode | SCRP-ALL | Mock mode returns fixture without API call |
| test_reads_top_topic | SCRP-01 | Agent reads top topic from topic_queue.json |
| test_word_count_rejected | SCRP-01 | Scripts >145 words return word_count_exceeded |
| test_hook_style_valid | SCRP-02 | All 5 HOOK_STYLES match SCRIPT_TOOL enum |
| test_narrative_arc_valid | SCRP-03 | All 4 NARRATIVE_ARCS match SCRIPT_TOOL enum |
| test_cta_present | SCRP-04 | SCRIPT_TOOL schema includes cta section; valid script ends with cta |
| test_combo_reuse_rejected | SCRP-05 | Excluded combo returns combo_reused rejection |
| test_structure_log_written | SCRP-06 | structure_log row inserted with correct hook/narrative |
| test_script_file_written | SCRP-07 | Script JSON written to data/{channel_id}/scripts/ |
| test_definition_rejected | SCRP-08 | 3 definition patterns each trigger definition_hook rejection |
| test_no_tension_rejected | SCRP-08 | Bland narration with no contrast words triggers no_tension |
| test_three_failures_marks_failed | SCRP-08/D-13 | 3 consecutive failures advance video to FAILED_SCRIPT |
| test_rejection_logged | SCRP-08/D-15 | Loguru WARNING emitted with rule= and Attempt in message |
| test_no_topics_raises | Edge case | RuntimeError raised with "No topics in queue" when file absent |
| test_get_recent_combos | SCRP-05 | Returns exactly limit rows, oldest excluded when 6 rows exist |

## Verification Results

```
python -m pytest tests/agents/test_script.py -q
15 passed in 1.02s

python -m pytest tests/ -q
84 passed in 1.34s
```

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] test_reads_top_topic used wrong kwarg name**
- **Found during:** Task 1 verification (first test run)
- **Issue:** Plan action used `title=` but helper function signature is `topic_title=`
- **Fix:** Changed to `topic_title="AI Revolution 2026"`
- **Files modified:** tests/agents/test_script.py
- **Commit:** 6b61c2a

**2. [Rule 1 - Bug] test_word_count_rejected failed at no_tension rule before word_count rule**
- **Found during:** Task 1 verification
- **Issue:** A 150-word narration of plain "word" repeated has no contrast words, so _validate rejects at no_tension (rule 4) before reaching word_count_exceeded (rule 5)
- **Fix:** Prepended "shocking" to the long narration so it passes the tension check and reaches the word_count rule
- **Files modified:** tests/agents/test_script.py
- **Commit:** 6b61c2a

**3. [Rule 1 - Bug] test_get_recent_combos non-deterministic due to same-second ts values**
- **Found during:** Task 1 verification
- **Issue:** All 6 INSERT statements ran in the same second; ORDER BY ts DESC LIMIT 5 had no stable ordering among ties, causing the wrong row to be excluded
- **Fix:** Used explicit ISO timestamp strings in INSERT statements (2026-01-01 through 2026-01-06) to make ordering fully deterministic
- **Files modified:** tests/agents/test_script.py
- **Commit:** 6b61c2a

## Self-Check: PASSED

- [x] tests/agents/test_script.py — FOUND
- [x] Commit 6b61c2a — FOUND
- [x] 15 tests passing
- [x] 84 total tests passing (no regressions)
- [x] All SCRP-* requirements have at least one test
