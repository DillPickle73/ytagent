# Phase 2: Research Agent - Context

**Gathered:** 2026-03-24
**Status:** Ready for planning

<domain>
## Phase Boundary

Deliver a Research Agent that analyzes competitor channels and trending topics to produce a ranked queue of documentary topics worth making videos about. The agent extends BaseAgent, uses yt-dlp for competitor scraping, pytrends for trend discovery (with fallback chain), scores topics using a deterministic formula informed by YouTube's recommendation cascade (FIRE model), and outputs a top-10 ranked queue. All data is channel-scoped and stored in SQLite + JSON output files.

</domain>

<decisions>
## Implementation Decisions

### Competitor Channels
- **D-01:** Competitor channels defined as a seed list in `config.yaml` under a `competitors` section. User provides 5-15 channel URLs/handles. No dynamic discovery.
- **D-02:** "Top 20 videos" means top 20 across ALL seed channels combined, ranked by view velocity (views / days since publish). Not per-channel.
- **D-03:** Time window for competitor videos: last 30 days.
- **D-04:** Metadata extracted per video: title, view count, publish date. No tags, descriptions, or engagement metrics beyond views.
- **D-05:** Breakout score computed for each video — compare video's view velocity against that channel's recent average. Videos significantly above average (2-3x) indicate topics breaking out of core audience into adjacent niches. Informed by the YouTube FIRE model (core → casual → niche → adjacent niche expansion).

### Fallback Chain
- **D-06:** Fail fast on pytrends — single attempt with short timeout (~10s). If it fails or returns empty, immediately fall to yt-dlp search. Log all failures per RSCH-06.
- **D-07:** yt-dlp search queries derived from competitor video titles (keyword extraction from already-scraped data). Self-reinforcing: no extra config needed.
- **D-08:** YouTube API `search.list` is the third fallback — stub the interface in M1 (returns empty when no credentials), lights up automatically when user adds YouTube API keys to `.env`. Follows BaseAgent auto-mock pattern (D-07 from Phase 1).

### Topic Scoring
- **D-09:** Claude-designed deterministic weighted formula. Factors: trend velocity, competitor view count, content gap, CPM-friendly keywords, breakout score. Weights baked into code, not user-configurable.
- **D-10:** Content gap = topic is trending (pytrends/yt-dlp) but NO competitor in the seed list published on it in the last 30 days. Simple presence/absence check.
- **D-11:** CPM-friendly keywords assessed via a keyword category list in `config.yaml` (e.g., finance, investing, AI, technology, business). Topics containing these keywords get a CPM boost in scoring.

### Topic Deduplication
- **D-12:** Keyword overlap deduplication — extract key terms from each topic, filter if new topic shares >60% of key terms with a published topic. Zero cost, no embeddings.
- **D-13:** 90-day expiry window on deduplication. Topics covered more than 90 days ago can be revisited if trending again. Matches the FIRE model — topics can reignite with new fuel.
- **D-14:** Published topics tracked in SQLite `topic_history` table (with topic keywords, publish date, video_id), NOT in a flat JSON file. Leverages existing Phase 1 DB infrastructure. The 90-day window is a simple SQL filter.

### Claude's Discretion
- Exact scoring formula weights (relative importance of each factor)
- Keyword extraction algorithm for dedup matching
- yt-dlp search query construction from competitor titles
- Breakout score threshold (what multiplier above channel average counts as "breakout")

</decisions>

<canonical_refs>
## Canonical References

**Downstream agents MUST read these before planning or implementing.**

### Project Specs
- `.planning/PROJECT.md` — Project vision, constraints, key decisions, architecture overview
- `.planning/REQUIREMENTS.md` — Full v1 requirements (RSCH-01 through RSCH-06 are Phase 2 scope)
- `.planning/ROADMAP.md` — Phase 2 goal, success criteria, dependencies

### Phase 1 Foundation
- `.planning/phases/01-infrastructure-foundation/01-CONTEXT.md` — BaseAgent pattern (D-07: auto-mock), fixture strategy (D-08), flat package layout (D-01), config boundary (D-05, D-06)
- `ytagent/agents/base.py` — BaseAgent class to extend (mock mode, retry, logging, cost tracking)
- `ytagent/db/schema.py` — Existing SQLite schema (will need `topic_history` table addition)
- `ytagent/db/state_machine.py` — Pipeline states and transitions
- `ytagent/config/` — Config loading (where `competitors` and `cpm_keywords` sections will live)
- `ytagent/tools/filesystem.py` — Channel-namespaced file storage

### Technology Stack
- `CLAUDE.md` §Technology Stack — yt-dlp, pytrends, google-api-python-client versions and notes
- `requirements.txt` — Pinned Python dependencies (yt-dlp, pytrends already included)

### Algorithm Context
- User-provided YouTube FIRE model explanation (captured in discussion) — describes how videos spread through core → casual → niche → adjacent niche audiences. Informs breakout score design and topic scoring philosophy.

</canonical_refs>

<code_context>
## Existing Code Insights

### Reusable Assets
- `BaseAgent` (ytagent/agents/base.py) — Research agent extends this. Provides auto-mock mode (no API key → fixtures), retry with backoff, per-agent logging, cost tracking.
- `ytagent/agents/fixtures/` — Directory for agent fixtures. Research agent will need its own fixture file for mock mode.
- `ytagent/db/schema.py` — SQLite schema initialization. Needs extension for `topic_history` table.
- `ytagent/tools/filesystem.py` — Channel-namespaced file paths. Use for `data/{channel_id}/topic_queue.json` output.

### Established Patterns
- Auto-mock via API key detection (Phase 1 D-07) — Research agent should mock yt-dlp/pytrends similarly when in dev mode or when those tools aren't available.
- Pydantic config validation (Phase 1 D-05) — `competitors` list and `cpm_keywords` list should be validated on load.
- Per-agent log file in `data/{channel_id}/logs/{agent_name}.log` — Research agent follows this pattern.

### Integration Points
- `config.yaml` — New sections: `competitors` (channel list), `research` (cpm_keywords, time_window, dedup settings)
- SQLite DB — New `topic_history` table with channel_id isolation
- `data/{channel_id}/topic_queue.json` — Output consumed by Script Agent (Phase 3)
- Orchestrator (`ytagent/orchestrator.py`) — Will need to call Research Agent (currently uses stubs per Phase 1 D-12/note about stub agents)

</code_context>

<specifics>
## Specific Ideas

### YouTube FIRE Model Integration
The user provided a detailed explanation of YouTube's recommendation algorithm as a wildfire analogy. Key insight for the Research Agent: topics that are "catching fire" (breaking out of core audience into adjacent niches) are the highest-value targets. The breakout score directly operationalizes this — a competitor video performing 2-3x above that channel's average likely broke into adjacent niches, signaling a topic with proven "fuel" beyond the core audience.

This philosophy should carry forward to Phase 3 (Script Agent) and Phase 5 (SEO/Thumbnails) — but implementation of those aspects is out of scope for Phase 2.

</specifics>

<deferred>
## Deferred Ideas

- **FIRE model for content creation** — User noted the algorithm factors should also inform how videos are *made* (hooks, retention, CTR optimization). Belongs in Phase 3 (Script Agent) and Phase 5 (SEO/Thumbnails).
- **YouTube API search.list full implementation** — Stubbed in M1, full implementation in M2 when API credentials are available.

</deferred>

---

*Phase: 02-research-agent*
*Context gathered: 2026-03-24*
