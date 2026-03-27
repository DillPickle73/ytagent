# Phase 4: Audio & Video Production - Context

**Gathered:** 2026-03-26
**Status:** Ready for planning

<domain>
## Phase Boundary

Deliver a Production Agent that takes a script JSON (from Phase 3) and produces a complete 50-60 second YouTube Short video with Kokoro TTS voiceover, Whisper-generated word-level captions, branded audio intro, CTA outro overlay, and visually varied fallback-mode content — all at $0 using MoviePy + Pillow. The agent extends BaseAgent, validates all outputs (audio duration, video size, audio track presence), and exports to the channel-namespaced renders directory. FLUX.1-schnell stills are generated when a HuggingFace API key is available, with Pillow abstract visuals as fallback.

</domain>

<decisions>
## Implementation Decisions

### Voice & TTS Configuration
- **D-01:** Deep authoritative male voice — single consistent Kokoro voice for channel brand identity. Think Coffeezilla/Cold Fusion narrator tone. Commanding, serious. Claude picks the best-fitting Kokoro preset (e.g., `am_adam`, `am_michael`).
- **D-02:** One voice always — no rotation. Builds brand recognition across all videos.
- **D-03:** Slightly fast, punchy pacing — target ~160-170 WPM. Matches Shorts energy and keeps viewers hooked.

### Caption Styling
- **D-04:** Word-by-word karaoke highlight — each word lights up as spoken, using Whisper's word-level timestamps. Top-performing Shorts style for 2025-2026.
- **D-05:** Bold white text with black stroke/shadow — maximum readability on any background. Clean, professional.
- **D-06:** Claude's Discretion: keyword emphasis — Claude decides whether to add accent-color highlighting for key words (numbers, names, emotional words). Can start uniform and add if straightforward.
- **D-07:** Center-bottom positioning above Shorts UI — captions placed at ~60-70% down the frame to avoid overlap with YouTube's like/comment/share buttons and description overlay.

### Visual Template System
- **D-08:** Keyword matching for B-roll → template mapping — parse B-roll direction text for keywords ("chart" → data viz, "aerial"/"establishing shot" → Ken Burns on still, "animation"/"text" → animated text on gradient). Deterministic, debuggable, no API cost.
- **D-09:** Claude's Discretion: template count — ship enough visual templates to satisfy VIDP-06 (no two consecutive videos use same visual template) without overbuilding. Minimum 3 core types from spec (gradient text, Ken Burns zoom-pan, data viz), expand if straightforward.
- **D-10:** Auto-generate FLUX.1 image prompts from B-roll directions — convert free-text B-roll descriptions into FLUX.1-schnell prompts automatically. Each script line with scene-relevant keywords gets a generated still for Ken Burns treatment.
- **D-11:** Pillow-generated abstract visuals as FLUX.1 fallback — when no HuggingFace API key is set, generate gradient backgrounds with geometric shapes and topic-relevant text using Pillow. Follows auto-mock pattern (Phase 1 D-07). Maintains $0 dev mode.

### Intro/Outro Branding
- **D-12:** No visual intro — audio-only brand cue. A short (~0.5s) signature sound effect (whoosh/chime/bass hit) plays before narration starts. Maximizes content time in 60s window.
- **D-13:** 2s intro time reallocated to content — effective video is ~57s content + 3s outro CTA overlay. VIDP-03 satisfied via audio brand cue (no dedicated visual intro consuming time).
- **D-14:** Text overlay CTA on final scene — "Follow for more [niche]" text appears over the last visual for the final 3s. CTA text pulled from script JSON `cta_text` field. No dedicated outro card.
- **D-15:** Bundle default royalty-free SFX — ship a default .wav in `ytagent/assets/intro_sfx.wav`. User can replace with their own file. Works out of the box.

### Claude's Discretion
- Exact Kokoro voice preset selection (within "deep authoritative male" constraint)
- Keyword emphasis implementation for captions (D-06)
- Number and variety of visual templates (D-09, must satisfy VIDP-06)
- Keyword-to-template mapping rules (D-08 specifics)
- FLUX.1 prompt generation from B-roll text
- Pillow fallback visual design (color palettes, shapes, layouts)
- Audio validation thresholds (expected duration range for AUDO-03)
- Video validation specifics (exact file size minimums for VIDP-07)

</decisions>

<canonical_refs>
## Canonical References

**Downstream agents MUST read these before planning or implementing.**

### Project Specs
- `.planning/PROJECT.md` -- Project vision, constraints, key decisions, architecture overview
- `.planning/REQUIREMENTS.md` -- Full v1 requirements (AUDO-01 through AUDO-03, VIDP-01 through VIDP-08 are Phase 4 scope)
- `.planning/ROADMAP.md` -- Phase 4 goal, success criteria, dependencies

### Phase 1 Foundation
- `.planning/phases/01-infrastructure-foundation/01-CONTEXT.md` -- BaseAgent pattern (D-07: auto-mock), fixture strategy (D-08), flat package layout (D-01), config boundary (D-05, D-06), system dep checks (D-09)
- `ytagent/agents/base.py` -- BaseAgent class to extend (mock mode, retry, logging, cost tracking)
- `ytagent/db/state_machine.py` -- Pipeline states and transitions (SCRIPTED -> PRODUCED)
- `ytagent/config/models.py` -- AppConfig with VideoConfig (width=1080, height=1920, max_duration_seconds=60)
- `ytagent/tools/filesystem.py` -- Channel-namespaced file storage for renders output

### Phase 3 Foundation
- `.planning/phases/03-script-agent/03-CONTEXT.md` -- Script JSON format (D-05: line-by-line array with narration/b_roll/section), B-roll as free-text (D-07), metadata fields (D-08)
- `ytagent/agents/script.py` -- ScriptAgent implementation pattern
- `ytagent/agents/fixtures/script_fixture.json` -- Example script JSON structure (input contract for Production Agent)

### Orchestrator Integration
- `ytagent/orchestrator.py` -- Has "production" stub at SCRIPTED -> PRODUCED transition (line 68-70). Must be wired to Production Agent.

### Technology Stack
- `CLAUDE.md` Technology Stack -- Kokoro TTS, espeak-ng, MoviePy 2.x, openai-whisper, Pillow, FLUX.1-schnell versions and notes
- `CLAUDE.md` Technology Stack -- MoviePy 2.x breaking changes: TextClip prefers Pillow backend on Windows, CompositeVideoClip constructor changes, explicit duration/fps handling
- `requirements.txt` -- Pinned Python dependencies

</canonical_refs>

<code_context>
## Existing Code Insights

### Reusable Assets
- `BaseAgent` (ytagent/agents/base.py) -- Production agent extends this. Provides auto-mock mode (no API key -> fixtures), retry with backoff, per-agent logging, cost tracking.
- `ytagent/agents/fixtures/` -- Directory for agent fixtures. Production agent needs its own fixture (mock rendered video or validation-passable stub).
- `ScriptAgent` (ytagent/agents/script.py) -- Reference implementation for extending BaseAgent with conn, config, channel_id params. Production agent follows same pattern.
- `AppConfig.video` (ytagent/config/models.py) -- Already has width=1080, height=1920, max_duration_seconds=60, max_narration_words=145.
- `script_fixture.json` -- Example input contract showing exact JSON structure the Production Agent consumes.

### Established Patterns
- Auto-mock via API key detection (Phase 1 D-07) -- Production agent should handle missing espeak-ng/ffmpeg gracefully (warn, return fixture or skip).
- Pydantic config validation (Phase 1 D-05) -- New config fields (kokoro voice, SFX path, HuggingFace token) should be Pydantic-validated.
- Per-agent log file in `data/{channel_id}/logs/{agent_name}.log`.
- Channel-scoped file output via `ytagent/tools/filesystem.py`.
- Agent dispatch pattern in orchestrator: query channel_id from DB, instantiate agent, call method (Phase 3 STATE.md note).

### Integration Points
- `ytagent/orchestrator.py` -- "production" agent stub at SCRIPTED -> PRODUCED. Must be wired to ProductionAgent.
- `data/{channel_id}/scripts/{topic_slug}.json` -- Input: read script JSON from Phase 3 output.
- `data/{channel_id}/renders/{topic_slug}.mp4` -- Output: final rendered video file.
- `videos` table -- State transition from SCRIPTED to PRODUCED on success.
- New asset directory needed: `ytagent/assets/` for bundled SFX file.

</code_context>

<specifics>
## Specific Ideas

### Shorts-Optimized Timing
The user chose to eliminate the visual intro entirely and reallocate that time to content. The effective video structure is:
- ~0.5s signature audio SFX (plays over the first visual)
- ~57s of narrated content with karaoke captions and varied visuals
- ~3s CTA text overlay on the final scene (narration may continue underneath)

This maximizes hook runway and content density within YouTube's 60s Shorts limit.

### Visual Variety Strategy
B-roll directions from the script (Phase 3 D-07) drive visual template selection via keyword matching. The system should feel like each video has a distinct visual personality even though all are generated from the same template library. VIDP-06 requires no two consecutive videos use the same visual template — this should be tracked similar to how Phase 3 tracks hook/narrative combos in structure_log.

### Caption Design Philosophy
Word-by-word karaoke with center-bottom positioning (above Shorts UI) is the modern standard for high-performing Shorts. The choice of bold white with black stroke is specifically to ensure readability regardless of what visual template is behind the text.

</specifics>

<deferred>
## Deferred Ideas

None -- discussion stayed within phase scope.

</deferred>

---

*Phase: 04-audio-video-production*
*Context gathered: 2026-03-26*
