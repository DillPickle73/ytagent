# Phase 1: Infrastructure & Foundation - Context

**Gathered:** 2026-03-24
**Status:** Ready for planning

<domain>
## Phase Boundary

Deliver a working project skeleton: config loading, SQLite database with multi-channel isolation, BaseAgent class with mock support, pipeline state machine with explicit transitions, orchestrator skeleton that processes one video at a time, and the full directory structure. End state: a video record can be created and transitioned through all pipeline states with channel isolation, and a BaseAgent subclass can make a (mocked) Claude API call with retry logic and logging.

</domain>

<decisions>
## Implementation Decisions

### Project Structure
- **D-01:** Flat package layout — single `ytagent/` package with sub-modules: `agents/`, `tools/`, `db/`, `config/`. Entry point: `python -m ytagent` via `__main__.py`.
- **D-02:** Approval UI lives inside the package at `ytagent/approval/` (app.py, templates/, static/) — not a separate top-level module.
- **D-03:** Tests mirror source structure: `tests/agents/test_base.py`, `tests/db/test_state_machine.py`, etc.
- **D-04:** Runtime output goes in `data/` (gitignored), namespaced by channel: `data/{channel_id}/scripts/`, `renders/`, `thumbnails/`, `metadata/`, `logs/`.

### Config Boundary
- **D-05:** Config is domain-grouped YAML (`config.yaml`) with sections: `pipeline`, `agents`, `video`, `quota`, `approval`. Pydantic validates all config on load — missing required fields or invalid types = immediate crash with clear error messages.
- **D-06:** `.env` holds ONLY API keys and tokens (ANTHROPIC_API_KEY, YOUTUBE_CLIENT_ID, YOUTUBE_CLIENT_SECRET, FAL_KEY, HUGGINGFACE_TOKEN). Everything else in `config.yaml`. Rule: if it's a secret, it's `.env`.

### Mock/Dev Strategy
- **D-07:** Auto-detect mock mode — BaseAgent checks for API key on init. If missing, returns static fixture responses and logs `[MOCK] No API key`. No flags needed; just works without keys.
- **D-08:** Static fixtures — each agent ships with realistic JSON fixtures in `ytagent/agents/fixtures/`. Deterministic, version-controlled, testable.
- **D-09:** System dependency checks (ffmpeg, espeak-ng) warn but don't block startup. Agents that need them fail gracefully at runtime. Python version check still blocks (hard requirement).

### State Machine
- **D-10:** Explicit transition map — a dict defines valid state transitions. Invalid transitions raise an error. States: QUEUED → SCRIPTED → PRODUCED → THUMBNAILED → SEO_DONE → PENDING_APPROVAL → APPROVED/REJECTED/DISCARDED. Failed states (FAILED_{STAGE}) supported.
- **D-11:** Auto-retry with limit — failed stages auto-retry up to 2 times with exponential backoff (2s → 4s → 8s). After max retries, stay in FAILED state for manual intervention. Retry count stored in DB.
- **D-12:** One video at a time — orchestrator processes one video through the full pipeline before starting the next. No concurrent video processing.
- **D-13:** Audit table — separate `state_transitions` table logs every state change: video_id, from_state, to_state, timestamp, error. Full history for debugging.

### Claude's Discretion
- **D-14:** Default channel_id strategy — Claude picks the simplest approach that scales to multi-channel (likely hardcoded `'default'` with config override).

</decisions>

<canonical_refs>
## Canonical References

**Downstream agents MUST read these before planning or implementing.**

### Project Specs
- `.planning/PROJECT.md` — Project vision, constraints, key decisions, architecture overview
- `.planning/REQUIREMENTS.md` — Full v1 requirements (INFRA-01 through INFRA-16 are Phase 1 scope)
- `.planning/ROADMAP.md` — Phase 1 goal, success criteria, and plan slots

### Technology Stack
- `CLAUDE.md` §Technology Stack — Complete recommended stack with versions, alternatives considered, and "What NOT to Use" list
- `CLAUDE.md` §Installation — Dependency install instructions and system dependency setup
- `requirements.txt` — Pinned Python dependencies

No external ADRs or specs — requirements fully captured in decisions above and referenced documents.

</canonical_refs>

<code_context>
## Existing Code Insights

### Reusable Assets
- None — greenfield project. No existing code beyond `CLAUDE.md`, `requirements.txt`, and `YTAgent_Prompt_Final.md`.

### Established Patterns
- None yet — Phase 1 establishes all patterns for future phases.

### Integration Points
- `requirements.txt` already defines all dependencies with version pins
- `CLAUDE.md` contains the full technology stack reference with version compatibility matrix

</code_context>

<specifics>
## Specific Ideas

No specific requirements — open to standard approaches within the decisions captured above.

</specifics>

<deferred>
## Deferred Ideas

None — discussion stayed within phase scope.

</deferred>

---

*Phase: 01-infrastructure-foundation*
*Context gathered: 2026-03-24*
