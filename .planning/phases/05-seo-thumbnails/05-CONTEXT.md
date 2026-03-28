# Phase 5: SEO & Thumbnails - Context

**Gathered:** 2026-03-28
**Status:** Ready for planning

<domain>
## Phase Boundary

Deliver a single combined SEO+Thumbnail Agent that takes a produced video's script JSON and generates: algorithm-optimized metadata (2 title variants, keyword-rich description, 15 tags, 3 Shorts hashtags) and a scroll-stopping 1280x720 thumbnail with bold text overlay. The agent uses one Claude API call (tool_use) to generate all metadata + thumbnail image prompt, then calls FLUX.1-schnell for the image (Pillow fallback when no HuggingFace key), and applies Pillow post-processing for text overlay. Output: metadata JSON to data/{channel_id}/metadata/{topic_slug}.json and thumbnail PNG to data/{channel_id}/thumbnails/{topic_slug}.png. Pipeline state transition: PRODUCED -> SEO_DONE (THUMBNAILED state removed).

</domain>

<decisions>
## Implementation Decisions

### Agent Architecture
- **D-01:** Single combined agent (`SeoThumbnailAgent`) — one agent handles both SEO metadata and thumbnail generation. One Claude API call produces all metadata + thumbnail image prompt. Non-Claude work (FLUX.1 image gen, Pillow post-processing) happens as sequential steps after the Claude call.
- **D-02:** Simplified pipeline — remove THUMBNAILED state. New flow: PRODUCED -> SEO_DONE -> PENDING_APPROVAL. Also remove FAILED_THUMBNAIL; collapse into FAILED_SEO. State machine transitions and orchestrator PIPELINE_STAGES must be updated.
- **D-03:** Pipeline order within agent: Claude generates SEO metadata (titles, description, tags, hashtags) + thumbnail image prompt in one tool_use call. Titles inform the thumbnail prompt naturally within the same context window.

### SEO Competitor Analysis
- **D-04:** Fresh yt-dlp topic search — broad YouTube search for the video's topic keyword, not scoped to seed competitor channels. Captures what's actually ranking for this specific topic right now.
- **D-05:** Extract titles and descriptions from top 10 results. Skip tags — YouTube tags have been largely irrelevant to the algorithm since 2019. Titles reveal curiosity-gap patterns; first 150 chars of descriptions reveal keyword density strategies.
- **D-06:** Simple implementation — one `yt-dlp` search call with `--flat-playlist --dump-json`, extract title + description from top 10 results. No dependency on ResearchAgent's cached data.

### Title Generation
- **D-07:** Mixed tone variants — Variant A is provocative curiosity-gap ("The $50B Lie Nobody Talks About"), Variant B is informational intrigue ("How One Decision Bankrupted a $50B Company"). Both <=70 chars per SEO-02.
- **D-08:** Two distinct tones per video — the Claude prompt instructs stylistic differentiation. Gives the approval UI (Phase 6) real optionality rather than two similar titles.
- **D-09:** Mixing styles across videos avoids pattern repetition that flags AI content. Human picks the best fit per-topic at the approval gate.

### Thumbnail Visual Style
- **D-10:** Dark/dramatic aesthetic — deep blacks, dark blues as base. High contrast for feed pop. Matches Coffeezilla/investigative documentary tone.
- **D-11:** Topic-driven accent colors — red for crime/scandal, blue for tech/AI, green/gold for money/finance. Dark base stays consistent (brand recognition), accent varies (visual diversity).
- **D-12:** Centered bold text overlay — 3-5 words, bold white or yellow text with stroke/shadow. Centered placement maximizes readability at mobile thumbnail preview size (120x68 px).
- **D-13:** Pillow fallback thumbnail ($0 mode) — dark gradient background + bold white centered text + colored accent bar. Same aesthetic as FLUX.1 version, just without the AI-generated imagery. Follows auto-mock pattern (Phase 1 D-07).

### Claude's Discretion
- Exact Claude system prompt wording for SEO metadata + thumbnail prompt generation
- Tool_use schema design (fields, constraints, descriptions)
- yt-dlp search query construction from topic data
- FLUX.1 image prompt engineering from titles + script summary
- Description keyword optimization strategy
- Tag selection algorithm (broad niche vs. specific topic mix)
- Hashtag selection for Shorts
- Pillow fallback design details (gradient colors, accent bar placement, font sizing)
- Topic-to-accent-color mapping rules
- Thumbnail text extraction from titles (which 3-5 words to use)

</decisions>

<canonical_refs>
## Canonical References

**Downstream agents MUST read these before planning or implementing.**

### Project Specs
- `.planning/PROJECT.md` — Project vision, constraints, key decisions, architecture overview
- `.planning/REQUIREMENTS.md` — Full v1 requirements (SEO-01 through SEO-05, THMB-01 through THMB-05 are Phase 5 scope)
- `.planning/ROADMAP.md` — Phase 5 goal, success criteria, dependencies

### Phase 1 Foundation
- `.planning/phases/01-infrastructure-foundation/01-CONTEXT.md` — BaseAgent pattern (D-07: auto-mock), fixture strategy (D-08), flat package layout (D-01), config boundary (D-05, D-06), state machine design (D-10)
- `ytagent/agents/base.py` — BaseAgent class to extend (mock mode, retry, logging, cost tracking)
- `ytagent/db/state_machine.py` — Pipeline states and transitions (PRODUCED -> THUMBNAILED -> SEO_DONE must be refactored)
- `ytagent/db/schema.py` — SQLite schema
- `ytagent/config/models.py` — AppConfig with ProductionConfig.hf_token_env (reuse for HuggingFace token)
- `ytagent/tools/filesystem.py` — Channel-namespaced file storage (thumbnails/, metadata/ subdirs already defined)

### Phase 3 Foundation
- `.planning/phases/03-script-agent/03-CONTEXT.md` — Script JSON format (D-05: line-by-line array with narration/b_roll/section), metadata fields (D-08: topic_slug, hook_style, narrative_arc, word_count, cta_text)
- `ytagent/agents/fixtures/script_fixture.json` — Example script JSON structure (input contract for SEO+Thumbnail Agent)

### Phase 4 Foundation
- `.planning/phases/04-audio-video-production/04-CONTEXT.md` — FLUX.1-schnell integration (D-10), Pillow fallback pattern (D-11), HuggingFace token config
- `ytagent/agents/production.py` — Reference for FLUX.1 image generation and Pillow processing patterns

### Orchestrator Integration
- `ytagent/orchestrator.py` — Has "thumbnail" and "seo" stubs at PRODUCED->THUMBNAILED and THUMBNAILED->SEO_DONE. Must be refactored to single agent at PRODUCED->SEO_DONE.

### Technology Stack
- `CLAUDE.md` Technology Stack — Pillow, FLUX.1-schnell via huggingface-hub, yt-dlp versions and notes

</canonical_refs>

<code_context>
## Existing Code Insights

### Reusable Assets
- `BaseAgent` (ytagent/agents/base.py) — SeoThumbnailAgent extends this. Auto-mock, retry, logging, cost tracking.
- `ProductionAgent` (ytagent/agents/production.py) — Reference for FLUX.1-schnell image generation and Pillow processing. Reuse the HuggingFace API call pattern and Pillow text rendering.
- `ProductionConfig.hf_token_env` — HuggingFace token already configured. SEO+Thumbnail agent can reuse or share the config field.
- `ytagent/agents/fixtures/` — Directory for agent fixtures. Needs SEO metadata fixture + thumbnail fixture for mock mode.
- `ytagent/tools/filesystem.py` — Channel-namespaced storage with `thumbnails/` and `metadata/` subdirs already defined.
- `script_fixture.json` — Input contract showing the JSON structure consumed by this agent.

### Established Patterns
- Single-shot Claude with tool_use for structured output (Phase 3 ScriptAgent pattern)
- Auto-mock via API key detection (Phase 1 D-07)
- Lazy imports for optional deps (Phase 4 pattern for kokoro/whisper/huggingface_hub)
- Pydantic config validation for new config fields
- Agent dispatch pattern in orchestrator: query channel_id from DB, instantiate agent, call method

### Integration Points
- `ytagent/orchestrator.py` — "thumbnail" and "seo" stubs must be refactored to single SeoThumbnailAgent dispatch
- `ytagent/db/state_machine.py` — Remove THUMBNAILED, FAILED_THUMBNAIL states; update transitions
- `data/{channel_id}/scripts/{topic_slug}.json` — Input: read script JSON from Phase 3/4 output
- `data/{channel_id}/metadata/{topic_slug}.json` — Output: SEO metadata
- `data/{channel_id}/thumbnails/{topic_slug}.png` — Output: final thumbnail
- `videos` table — State transition from PRODUCED to SEO_DONE on success

</code_context>

<specifics>
## Specific Ideas

### Psychology-Driven Thumbnails
Dark/dramatic thumbnails exploit the Von Restorff isolation effect — dark images pop in YouTube's predominantly bright/white feed. The documentary niche (Coffeezilla, Johnny Harris, CNBC) has established this as the credibility signal. Topic-driven accent colors (red=danger/crime, blue=tech, green=money) add emotional arousal while maintaining brand consistency through the dark base.

### Title Variant Strategy
Two stylistically different title variants (provocative vs. informational) per video turns the approval UI into a real decision point. The human reviewer picks the tone that best fits each specific topic, rather than choosing between two near-identical options. Over time, this builds a mixed title style across the channel that looks authentically human-curated.

### Unified Agent Efficiency
By generating all metadata + thumbnail prompt in a single Claude tool_use call, the agent avoids sending the same script/topic context twice. The titles generated in the SEO portion naturally flow into the thumbnail prompt — Claude has the full context to create a visually relevant image prompt that matches the title's hook.

</specifics>

<deferred>
## Deferred Ideas

None — discussion stayed within phase scope.

</deferred>

---

*Phase: 05-seo-thumbnails*
*Context gathered: 2026-03-28*
