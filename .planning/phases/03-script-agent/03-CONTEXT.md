# Phase 3: Script Agent - Context

**Gathered:** 2026-03-25
**Status:** Ready for planning

<domain>
## Phase Boundary

Deliver a Script Agent that takes the top topic from the research queue and generates a structurally diverse YouTube Shorts script (<=145 words narration) with a pattern-interrupt hook, 3-act narrative arc, editorial stance, closing CTA, and per-line B-roll direction notes. The agent enforces structural diversity by avoiding the last 5 videos' hook/narrative combinations, rejects scripts that violate quality rules (definitions, hook reuse, lack of tension), and logs structure choices to the DB. Output is structured JSON saved to the channel-namespaced scripts directory.

</domain>

<decisions>
## Implementation Decisions

### Prompt Strategy
- **D-01:** Single-shot with tool_use — one Claude API call with a detailed system prompt and tool_use to force structured JSON output. No multi-turn refinement loop.
- **D-02:** FIRE-informed system prompt — the system prompt includes the YouTube FIRE model philosophy (content that spreads from core to adjacent audiences), not just mechanical structural rules. Gives Claude creative direction beyond formula.
- **D-03:** Context injection — each call receives the topic details (title, trend data, score rationale from queue) plus the last 5 hook_style/narrative_arc combos from structure_log. No competitor titles injected.
- **D-04:** Model from config — uses `agents.script_model` from AppConfig (currently `claude-opus-4-5`). No hardcoded model override.

### Script JSON Format
- **D-05:** Line-by-line array structure — script output is a JSON object with a `lines` array where each element has `narration`, `b_roll`, and `section` (hook|setup|conflict|resolution|cta) fields. Tool_use schema enforces this structure.
- **D-06:** Include source context — script JSON includes `topic_title`, `trend_score`, and `source` (pytrends/yt-dlp/competitor) from the topic queue for traceability in the approval UI (Phase 6).
- **D-07:** Free-text B-roll directions — each line gets a free-text string describing the visual (e.g., "Stock chart animation, green arrow up"). No categorized type tags. Phase 4 interprets these into MoviePy visuals.
- **D-08:** Top-level metadata — JSON includes `topic_slug`, `hook_style`, `narrative_arc`, `word_count`, `cta_text` alongside the `lines` array.

### Diversity Enforcement
- **D-09:** 4 narrative arcs — `mystery_reveal`, `underdog_rise`, `downfall`, `cause_and_effect`. Combined with 5 hook styles (shocking_stat, question, bold_claim, mini_story, controversy) = 20 unique combinations.
- **D-10:** Sliding window of 5 — never repeat a hook+narrative combo from the last 5 videos (queried from structure_log table). With 20 combos, there are always 15+ valid options.
- **D-11:** Belt and suspenders enforcement — excluded combos are injected into the Claude prompt (creative avoidance) AND validated via post-generation code check on the output JSON (hard guarantee). If code check fails, retry.

### Self-Rejection Rules
- **D-12:** Code heuristics for narrative tension — check for concrete signals: no conflict/contrast words, all neutral declarative statements, no setup-to-payoff structure. Fast, deterministic, no extra API cost.
- **D-13:** 3 retries total — 1 initial generation + 2 retries. Each retry includes the rejection reason in the prompt. After 3 failures, mark video as FAILED_SCRIPT. Matches pipeline retry pattern from Phase 1 D-11.
- **D-14:** Pattern matching for definitions — reject if first narration line matches patterns like "X is...", "X refers to...", "X means...", "The definition of...". Simple regex on the hook line.
- **D-15:** Log all rejections — each rejection is logged to the agent log file with: which rule triggered, the rejected script's hook line, and attempt number. Diagnostic data for tuning prompts over time.

### Claude's Discretion
- Exact system prompt wording and FIRE model integration language
- Tension heuristic implementation details (which conflict/contrast words to check)
- How to extract topic details from the research queue JSON
- Tool_use schema field descriptions and constraints
- Definition pattern regex specifics (beyond the core patterns listed in D-14)

</decisions>

<canonical_refs>
## Canonical References

**Downstream agents MUST read these before planning or implementing.**

### Project Specs
- `.planning/PROJECT.md` -- Project vision, constraints, key decisions, architecture overview
- `.planning/REQUIREMENTS.md` -- Full v1 requirements (SCRP-01 through SCRP-08 are Phase 3 scope)
- `.planning/ROADMAP.md` -- Phase 3 goal, success criteria, dependencies

### Phase 1 Foundation
- `.planning/phases/01-infrastructure-foundation/01-CONTEXT.md` -- BaseAgent pattern (D-07: auto-mock), fixture strategy (D-08), flat package layout (D-01), config boundary (D-05, D-06)
- `ytagent/agents/base.py` -- BaseAgent class to extend (mock mode, retry, logging, cost tracking)
- `ytagent/db/schema.py` -- SQLite schema with `structure_log` table (hook_style, narrative columns) and `videos` table
- `ytagent/db/state_machine.py` -- Pipeline states and transitions (QUEUED -> SCRIPTED)
- `ytagent/config/models.py` -- AppConfig with `agents.script_model` and `video.max_narration_words`
- `ytagent/tools/filesystem.py` -- Channel-namespaced file storage for scripts output

### Phase 2 Foundation
- `.planning/phases/02-research-agent/02-CONTEXT.md` -- Research agent decisions, FIRE model philosophy (specifics section), topic queue format
- `ytagent/agents/research.py` -- ResearchAgent pattern for extending BaseAgent with conn, config, channel_id
- Topic queue output: `data/{channel_id}/topic_queue.json` -- input consumed by Script Agent

### Technology Stack
- `CLAUDE.md` Technology Stack -- Anthropic SDK version, tool_use support
- `requirements.txt` -- Pinned Python dependencies

</canonical_refs>

<code_context>
## Existing Code Insights

### Reusable Assets
- `BaseAgent` (ytagent/agents/base.py) -- Script agent extends this. Provides auto-mock mode (no API key -> fixtures), retry with backoff, per-agent logging, cost tracking.
- `ytagent/agents/fixtures/` -- Directory for agent fixtures. Script agent needs its own fixture file for mock mode.
- `structure_log` table (ytagent/db/schema.py) -- Already has hook_style, narrative, video_id, channel_id columns. Ready for SCRP-06.
- `ResearchAgent` (ytagent/agents/research.py) -- Reference implementation for how to extend BaseAgent with conn, config, channel_id params.
- `AppConfig.agents.script_model` (ytagent/config/models.py) -- Already configured as "claude-opus-4-5".
- `AppConfig.video.max_narration_words` -- Already set to 145.

### Established Patterns
- Auto-mock via API key detection (Phase 1 D-07) -- Script agent should return fixture script JSON when no API key present.
- Pydantic config validation (Phase 1 D-05) -- Any new config fields should be Pydantic-validated.
- Per-agent log file in `data/{channel_id}/logs/{agent_name}.log` -- Script agent follows this pattern.
- Channel-scoped file output via `ytagent/tools/filesystem.py`.

### Integration Points
- `ytagent/orchestrator.py` -- Has "script" agent stub at QUEUED -> SCRIPTED transition. Must be wired to ScriptAgent.
- `data/{channel_id}/topic_queue.json` -- Input: read top topic from research output.
- `data/{channel_id}/scripts/{topic_slug}.json` -- Output: structured script JSON.
- `structure_log` table -- Write hook_style and narrative_arc after successful generation.
- `videos` table -- State transition from QUEUED to SCRIPTED on success.

</code_context>

<specifics>
## Specific Ideas

### FIRE Model Integration
The system prompt should convey the FIRE model philosophy from Phase 2: scripts should create content that "catches fire" -- spreading from core documentary enthusiasts to adjacent audiences (tech workers, finance people, curious generalists). This means hooks should be relatable beyond the niche, and narratives should have universal emotional resonance (curiosity, outrage, wonder), not just niche factual interest.

### Script JSON Preview
```json
{
  "topic_slug": "ai-ceo-fired",
  "topic_title": "AI Replaces CEO and Stock Soars",
  "trend_score": 8.4,
  "source": "pytrends",
  "hook_style": "shocking_stat",
  "narrative_arc": "mystery_reveal",
  "word_count": 138,
  "lines": [
    {
      "narration": "A CEO was just replaced by an AI...",
      "b_roll": "Corporate office establishing shot, zoom to empty chair",
      "section": "hook"
    },
    {
      "narration": "And the company's stock went up 15%.",
      "b_roll": "Stock chart animation, green arrow up",
      "section": "setup"
    }
  ],
  "cta_text": "Follow for more AI disruption stories"
}
```

</specifics>

<deferred>
## Deferred Ideas

None -- discussion stayed within phase scope.

</deferred>

---

*Phase: 03-script-agent*
*Context gathered: 2026-03-25*
