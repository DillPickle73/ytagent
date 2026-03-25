# Phase 1: Infrastructure & Foundation - Discussion Log

> **Audit trail only.** Do not use as input to planning, research, or execution agents.
> Decisions are captured in CONTEXT.md — this log preserves the alternatives considered.

**Date:** 2026-03-24
**Phase:** 01-infrastructure-foundation
**Areas discussed:** Project structure, Config boundary, Mock/dev strategy, State machine behavior

---

## Project Structure

### Package Layout

| Option | Description | Selected |
|--------|-------------|----------|
| Flat package | Single `ytagent/` package with sub-modules, `python -m ytagent` entry point | ✓ |
| Flat scripts | Top-level directories with `run.py`, no package structure | |

**User's choice:** Flat package
**Notes:** None

### Approval UI Location

| Option | Description | Selected |
|--------|-------------|----------|
| Inside package | `ytagent/approval/` — keeps everything in one importable package | ✓ |
| Separate top-level | `approval/` at project root as its own mini-app | |

**User's choice:** Inside package
**Notes:** None

### Test Organization

| Option | Description | Selected |
|--------|-------------|----------|
| Mirror source | `tests/` mirrors `ytagent/` structure | ✓ |
| Flat tests | All test files in `tests/` root | |

**User's choice:** Mirror source
**Notes:** None

### Default Channel ID

| Option | Description | Selected |
|--------|-------------|----------|
| Hardcoded 'default' | `channel_id='default'` when no channel specified | |
| From config.yaml | Channel list in config file | |
| You decide | Claude picks | ✓ |

**User's choice:** You decide
**Notes:** Claude's discretion on simplest approach that scales

---

## Config Boundary

### Config Structure

| Option | Description | Selected |
|--------|-------------|----------|
| Grouped by domain | Sections for pipeline, agents, video, scheduling, etc. with Pydantic validation | ✓ |
| Flat key-value | Simple flat keys, easier env var overrides | |

**User's choice:** Grouped by domain
**Notes:** None

### .env vs config.yaml Boundary

| Option | Description | Selected |
|--------|-------------|----------|
| Secrets-only in .env | .env holds ONLY API keys/tokens. Everything else in config.yaml | ✓ |
| Env overrides config | .env has secrets + any config value overridable via env vars | |

**User's choice:** Secrets-only in .env
**Notes:** None

### Validation Strictness

| Option | Description | Selected |
|--------|-------------|----------|
| Fail-fast on errors | Pydantic validates all config on load. Invalid = crash with clear error | ✓ |
| Warn and default | Log warnings but fill defaults and continue | |

**User's choice:** Fail-fast on errors
**Notes:** None

---

## Mock/Dev Strategy

### Missing API Key Behavior

| Option | Description | Selected |
|--------|-------------|----------|
| Auto-detect and mock | BaseAgent checks for key, returns fixtures if missing. No flags needed | ✓ |
| Explicit dry-run flag | config.yaml `dev_mode: true` toggles mocks | |
| Both | Auto-detect + explicit flag | |

**User's choice:** Auto-detect and mock
**Notes:** None

### Mock Response Type

| Option | Description | Selected |
|--------|-------------|----------|
| Static fixtures | JSON fixtures in `agents/fixtures/`. Deterministic, version-controlled | ✓ |
| Template-generated | Templates with random variation. More realistic but non-deterministic | |

**User's choice:** Static fixtures
**Notes:** None

### System Dependency Checks

| Option | Description | Selected |
|--------|-------------|----------|
| Warn but continue | Log warnings for missing deps, let pipeline start. Fail at runtime | ✓ |
| Block startup | Missing deps = crash | |

**User's choice:** Warn but continue
**Notes:** Python version check still blocks (hard requirement)

---

## State Machine Behavior

### Transition Enforcement

| Option | Description | Selected |
|--------|-------------|----------|
| Explicit transition map | Dict of valid transitions. Invalid = error | ✓ |
| Free transitions + logging | Any transition allowed, all logged | |

**User's choice:** Explicit transition map
**Notes:** None

### Retry Behavior

| Option | Description | Selected |
|--------|-------------|----------|
| Auto-retry with limit | Up to 2 retries with exponential backoff. Then FAILED state | ✓ |
| Manual-only retry | Failed = stuck until user intervenes | |

**User's choice:** Auto-retry with limit
**Notes:** None

### Concurrency

| Option | Description | Selected |
|--------|-------------|----------|
| One at a time | Process one video fully before starting next | ✓ |
| Concurrent stages | Multiple videos in different stages simultaneously | |

**User's choice:** One at a time
**Notes:** Matches INFRA-11 requirement

### State Audit

| Option | Description | Selected |
|--------|-------------|----------|
| Audit table | Separate `state_transitions` table with full history | ✓ |
| Video record only | Just update current_state column | |

**User's choice:** Audit table
**Notes:** None

---

## Claude's Discretion

- Default channel_id strategy (D-14)

## Deferred Ideas

None — discussion stayed within phase scope.
