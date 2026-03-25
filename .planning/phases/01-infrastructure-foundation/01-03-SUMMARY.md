---
phase: 01-infrastructure-foundation
plan: 03
subsystem: agents-orchestrator
tags: [base-agent, orchestrator, mock-mode, retry, cost-tracking, multi-channel, tdd]
dependency_graph:
  requires:
    - 01-01 (AppConfig, load_config, ensure_channel_dirs)
    - 01-02 (init_db, PipelineState, advance_state, create_video, YouTubeQuotaTracker)
  provides:
    - BaseAgent with mock mode, retry backoff, loguru logging, cost tracking
    - Orchestrator skeleton processing video QUEUED -> PENDING_APPROVAL
    - Full python -m ytagent entry point wiring all components
  affects:
    - All future agent classes (inherit from BaseAgent)
    - All future pipeline phases (use Orchestrator)
tech_stack:
  added:
    - anthropic SDK (Anthropic client, RateLimitError, InternalServerError, APIConnectionError, APITimeoutError)
    - loguru (per-agent file sinks with dedup guard)
  patterns:
    - RETRYABLE error tuple with BACKOFF = [2, 4, 8] exponential delays
    - Class-level _log_sinks dict prevents duplicate loguru sinks across instances
    - Fixture-based mock mode: no API key -> return base_fixture.json
    - Cost tracking appended to data/{channel_id}/logs/api_costs.json
    - PIPELINE_STAGES list drives orchestrator stage iteration
key_files:
  created:
    - ytagent/agents/base.py
    - ytagent/orchestrator.py
    - tests/agents/__init__.py
    - tests/agents/test_base.py
    - tests/test_orchestrator.py
    - tests/test_multi_channel.py
  modified:
    - ytagent/agents/__init__.py (added BaseAgent export)
    - ytagent/__main__.py (wired init_db, Orchestrator, demo subcommand)
decisions:
  - "AgentUnderTest name used in tests instead of TestAgent to avoid pytest collection warning (class with __init__ constructor)"
  - "RateLimitError requires message + body positional args in current anthropic SDK — test updated to match actual constructor signature"
  - "Orchestrator uses stub agents in Phase 1; real agents wired Phases 2-5"
metrics:
  duration_minutes: 3
  completed_date: "2026-03-24"
  tasks_completed: 3
  files_created: 6
  files_modified: 2
---

# Phase 01 Plan 03: BaseAgent, Orchestrator, and Entry Point Summary

**One-liner:** BaseAgent with auto-mock/fixture, exponential retry ([2,4,8]s), loguru per-agent sinks, and JSON cost tracking; Orchestrator advancing video QUEUED->PENDING_APPROVAL through stub pipeline stages.

## Tasks Completed

| Task | Name | Commit | Files |
|------|------|--------|-------|
| 1 | BaseAgent with auto-mock, retry, logging, cost tracking | 28d6d06 | ytagent/agents/base.py, ytagent/agents/__init__.py |
| 2 | Orchestrator skeleton + wire entry point | 946a3ba | ytagent/orchestrator.py, ytagent/__main__.py |
| 3 | Tests for BaseAgent, orchestrator, multi-channel integration | 60e2628 | tests/agents/test_base.py, tests/test_orchestrator.py, tests/test_multi_channel.py |

## What Was Built

**BaseAgent (`ytagent/agents/base.py`):**
- Mock mode activates when `ANTHROPIC_API_KEY` is not set; returns `base_fixture.json`
- Real mode: calls `anthropic.Anthropic.messages.create()` with retry on `RETRYABLE` errors
- Backoff: 2s, 4s, 8s — raises on 4th failure
- Loguru file sink per agent: `data/{channel_id}/logs/{agent_name}.log`
- Dedup guard: `BaseAgent._log_sinks` dict prevents adding the same sink twice
- `_log_call()` computes approximate cost (sonnet-4-5 pricing, verify at billing)
- `_append_cost_log()` appends to `data/{channel_id}/logs/api_costs.json`

**Orchestrator (`ytagent/orchestrator.py`):**
- `PIPELINE_STAGES`: 5 stages, QUEUED -> SCRIPTED -> PRODUCED -> THUMBNAILED -> SEO_DONE -> PENDING_APPROVAL
- `process_video()`: iterates stages, skips already-passed states, logs stub agent invocations
- Error handling: routes to `STAGE_FAIL_MAP` fail states, respects `max_retries`
- `run()`: creates video from `topic_slug` or picks oldest QUEUED; returns final state or None

**Entry point (`ytagent/__main__.py`):**
- Wired: `init_db()`, `ensure_channel_dirs()`, `Orchestrator`
- `python -m ytagent`: shows startup checks + initialization message
- `python -m ytagent demo`: creates demo-topic video, processes through full pipeline, prints final state

## Verification

```
$ python -m ytagent demo
Demo complete. Final state: PENDING_APPROVAL

$ pytest tests/ -v
36 passed in 1.02s
```

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] RateLimitError constructor signature mismatch**
- **Found during:** Task 3 (test_retry_logic test run)
- **Issue:** `RateLimitError(response=response)` raises `TypeError: missing required argument 'message'` in the installed anthropic SDK version
- **Fix:** Updated test to pass `message`, `response`, and `body` args: `RateLimitError(message="rate limit exceeded", response=http_response, body={...})`
- **Files modified:** tests/agents/test_base.py
- **Commit:** 60e2628

**2. [Rule 1 - Bug] TestAgent name causes pytest collection warning**
- **Found during:** Task 3 (pytest output)
- **Issue:** Class named `TestAgent` with `__init__` constructor triggers `PytestCollectionWarning: cannot collect test class 'TestAgent' because it has a __init__ constructor`
- **Fix:** Renamed `TestAgent` -> `AgentUnderTest` throughout the test file
- **Files modified:** tests/agents/test_base.py
- **Commit:** 60e2628

## Known Stubs

- **`ytagent/orchestrator.py` lines 60-63:** Agent stub log `"Agent '{agent_name}' would run here (stub)"` — all 4 pipeline agents (script, production, thumbnail, seo) are no-ops in Phase 1. These will be wired in Phases 2-5. The orchestrator's goal (state machine advancement) is fully achieved; only the actual work agents are deferred.

## Self-Check

Files created/modified:

- [x] ytagent/agents/base.py — contains `class BaseAgent`, `RETRYABLE`, `BACKOFF`, `_log_sinks`
- [x] ytagent/agents/__init__.py — exports `BaseAgent`
- [x] ytagent/orchestrator.py — contains `class Orchestrator`, `PIPELINE_STAGES`, `PENDING_APPROVAL`
- [x] ytagent/__main__.py — contains `from ytagent.orchestrator import Orchestrator`
- [x] tests/agents/__init__.py — empty init file
- [x] tests/agents/test_base.py — 7 tests including retry and cost log
- [x] tests/test_orchestrator.py — 4 orchestrator tests
- [x] tests/test_multi_channel.py — 3 multi-channel tests

Commits:
- [x] 28d6d06 — feat(01-03): BaseAgent
- [x] 946a3ba — feat(01-03): Orchestrator + entry point
- [x] 60e2628 — test(01-03): Tests

## Self-Check: PASSED
