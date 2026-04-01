# Project Retrospective

*A living document updated after each milestone. Lessons feed forward into future planning.*

## Milestone: v1.0 -- MVP

**Shipped:** 2026-03-31
**Phases:** 6 | **Plans:** 16 | **Commits:** 109

### What Was Built
- Complete local pipeline: research -> script -> audio/video -> SEO/thumbnails -> approval gate
- 5 specialized agents (Research, Script, Production, SeoThumbnail, Approval) + orchestrator
- Multi-channel architecture from day one with channel-scoped DB, files, and agent context
- Flask approval UI with dark theme, video preview, quality ratings feedback loop
- Full $0 fallback mode: Pillow visuals, mock TTS, fixture-based agents

### What Worked
- TDD approach: writing tests alongside each agent caught integration issues early
- Mock/fixture pattern: every agent has a fixture JSON for $0 dev mode, making iteration fast
- Combined agents where natural (SEO+Thumbnail in one Claude call saved API cost and complexity)
- Phase dependency chain (infra -> research -> script -> production -> SEO -> approval) matched the data flow perfectly
- tool_use for structured output: reliable JSON parsing without regex gymnastics
- Lazy imports pattern: heavy deps (kokoro, whisper, moviepy) only loaded when actually needed

### What Was Inefficient
- Summary one-liner extraction didn't work for most phases -- summary format wasn't standardized early enough
- Some ROADMAP checkboxes got out of sync (Phases 2 and 6 showed unchecked despite completion)
- Phase 3 Plan 01 took 171 units (outlier) -- script agent complexity was underestimated in planning
- State machine underwent mid-milestone refactor (removing THUMBNAILED state in Phase 5) -- could have been caught in roadmap design

### Patterns Established
- Agent dispatch pattern: query channel_id from DB, instantiate agent, call method
- FAILED_STATES guard in orchestrator: prevents double advance_state when agent sets FAILED internally
- Monkeypatch Path in test modules to redirect file writes to tmp_path
- Flask application factory pattern with pre-built DB connection for testability
- Lazy import pattern for optional heavy dependencies

### Key Lessons
1. Plan state machine transitions across ALL phases before Phase 1 -- the THUMBNAILED removal in Phase 5 required touching code from Phase 1
2. Fixture-based mock mode is essential for $0 dev -- every agent should have a fixture from the start
3. Combined agents (SEO+Thumbnail) work when the data naturally flows together; don't split for organizational purity
4. Word counts in plan documents can't be trusted -- always compute programmatically

### Cost Observations
- Model mix: primarily opus for planning/discussion, sonnet for execution agents
- All development at $0 using mock mode and fixtures
- Production cost estimate: ~$1.74/video for AI clips (untested, deferred to v2)

---

## Cross-Milestone Trends

### Process Evolution

| Milestone | Commits | Phases | Key Change |
|-----------|---------|--------|------------|
| v1.0 | 109 | 6 | Established agent patterns, TDD, fixture-based dev |

### Cumulative Quality

| Milestone | Python LOC | Agents | Pipeline Stages |
|-----------|-----------|--------|-----------------|
| v1.0 | 13,772 | 5 | 7 (QUEUED through APPROVED) |

### Top Lessons (Verified Across Milestones)

1. Design state machines holistically before building -- transitions affect every phase
2. $0 dev mode (fixtures + mocks) is non-negotiable for rapid iteration
