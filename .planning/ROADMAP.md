# Roadmap: YTAgent

## Milestones

- v1.0 MVP -- Phases 1-6 (shipped 2026-03-31) | [Archive](milestones/v1.0-ROADMAP.md)
- v2.0 Local-First Pipeline -- Phases 7-9 (in progress)

## Phases

<details>
<summary>v1.0 MVP (Phases 1-6) -- SHIPPED 2026-03-31</summary>

- [x] Phase 1: Infrastructure & Foundation (3/3 plans) -- completed 2026-03-25
- [x] Phase 2: Research Agent (3/3 plans) -- completed 2026-03-26
- [x] Phase 3: Script Agent (3/3 plans) -- completed 2026-03-27
- [x] Phase 4: Audio & Video Production (3/3 plans) -- completed 2026-03-28
- [x] Phase 5: SEO & Thumbnails (2/2 plans) -- completed 2026-03-28
- [x] Phase 6: Approval Gate (2/2 plans) -- completed 2026-03-30

</details>

### v2.0 Local-First Pipeline (In Progress)

**Milestone Goal:** Migrate the entire agent pipeline from cloud APIs to fully local inference (Gemma 4 via LM Studio + LTX-2 via wan2gp), achieving $0 production cost with AI-quality video output.

- [x] **Phase 7: LLM Backend Migration** - Replace Anthropic SDK with OpenAI-compatible SDK targeting LM Studio, migrate structured output to JSON Schema -- completed 2026-04-13
- [x] **Phase 8: wan2gp Video Clip Integration** - New wan2gp client, ProductionAgent rewrite for LTX-2 video clips, Pillow fallback preserved -- completed 2026-04-19
- [x] **Phase 9: VRAM Orchestration & Integration** - Sequential model handoff, automated unload between LLM and video generation, end-to-end pipeline test -- completed 2026-04-20

## Phase Details

### Phase 7: LLM Backend Migration
**Goal**: All agents use local Gemma 4 via LM Studio with no cloud API dependency
**Depends on**: Phase 6 (v1.0 complete)
**Requirements**: LLM-01, LLM-02, LLM-03, LLM-04, LLM-05, LLM-06, CONF-01, CONF-03, CONF-04
**Success Criteria** (what must be TRUE):
  1. Running `YTAGENT_MOCK=1 python run.py` completes script + SEO generation without any Anthropic SDK import errors or API calls
  2. ScriptAgent and SeoThumbnailAgent return correctly-structured JSON objects parsed from response_format output (not tool_use)
  3. Cost tracker logs $0.00 with token counts for every LLM call
  4. BaseAgent retries automatically on connection errors and timeouts from the OpenAI SDK
  5. LM Studio URL and model name are configurable in config.yaml without code changes
**Plans:** 2 plans
Plans:
- [x] 07-01-PLAN.md -- Config + BaseAgent migration to OpenAI SDK
- [x] 07-02-PLAN.md -- ScriptAgent + SeoThumbnailAgent structured output migration
**UI hint**: no

### Phase 8: wan2gp Video Clip Integration
**Goal**: ProductionAgent generates real LTX-2 video clips via wan2gp and falls back to Pillow stills when wan2gp is unavailable
**Depends on**: Phase 7
**Requirements**: VIDG-01, VIDG-02, VIDG-03, VIDG-04, VIDG-05, CONF-02
**Success Criteria** (what must be TRUE):
  1. When wan2gp is available, ProductionAgent generates one ~10s video clip per script line and concatenates them into a 720x1280 portrait Short
  2. When wan2gp is unavailable (USE_AI_VIDEO=False or server down), pipeline falls back to Pillow stills and completes at $0
  3. Final assembled video plays correctly in the Flask approval UI with captions, SFX intro, and CTA outro intact
  4. wan2gp session connects, generates, and closes cleanly with no leaked processes or GPU handles
**Plans:** 4 plans
Plans:
- [x] 08-01-PLAN.md -- Wave 0 compatibility gates: verify ltx2_distilled settings schema + shared-venv import + integration test scaffolding (halted with subprocess pivot)
- [x] 08-02-PLAN.md -- Wave 1: Wan2gpConfig (CONF-02) + config.yaml/.env.example + Pillow fallback resize to 720x1280
- [x] 08-03-PLAN.md -- Wave 1: Wan2gpClient wrapper (VIDG-01) with T-08-01/02/03 mitigations + unit tests
- [x] 08-04-PLAN.md -- Wave 2: produce() integration + captions 1280px + VideoFileClip + ffprobe 720x1280 assertion + GPU integration tests + manual UI check
**UI hint**: no

### Phase 9: VRAM Orchestration & Integration
**Goal**: Full pipeline runs end-to-end with sequential VRAM handoff -- LLM tasks complete first, model unloads, then video generation starts
**Depends on**: Phase 8
**Requirements**: VRAM-01, VRAM-02, VRAM-03
**Success Criteria** (what must be TRUE):
  1. Running a full pipeline cycle (research -> script -> SEO -> production) completes without OOM errors on a consumer GPU
  2. Orchestrator triggers LM Studio model unload before starting wan2gp; log shows the handoff sequence
  3. If automated unload fails, pipeline logs a warning and continues rather than crashing
**Plans**: TBD
**UI hint**: no

## Progress

| Phase | Milestone | Plans Complete | Status | Completed |
|-------|-----------|----------------|--------|-----------|
| 1. Infrastructure & Foundation | v1.0 | 3/3 | Complete | 2026-03-25 |
| 2. Research Agent | v1.0 | 3/3 | Complete | 2026-03-26 |
| 3. Script Agent | v1.0 | 3/3 | Complete | 2026-03-27 |
| 4. Audio & Video Production | v1.0 | 3/3 | Complete | 2026-03-28 |
| 5. SEO & Thumbnails | v1.0 | 2/2 | Complete | 2026-03-28 |
| 6. Approval Gate | v1.0 | 2/2 | Complete | 2026-03-30 |
| 7. LLM Backend Migration | v2.0 | 2/2 | Complete | 2026-04-13 |
| 8. wan2gp Video Clip Integration | v2.0 | 4/4 | Complete | 2026-04-19 |
| 9. VRAM Orchestration & Integration | v2.0 | 6/6 | Complete | 2026-04-20 |

## Backlog

### Phase 999.1: TTS narration too short — Kokoro ~25s output vs 40-70s band (BACKLOG)

**Goal:** [Captured for future planning] Diagnose and fix the underlying cause of Kokoro TTS output landing well under the ProductionAgent's expected 40-70s band. Observed 24.9s narration on 2026-04-19 run3 for "ai-replaced-ceos"; `production.py:142` logs a WARNING and the pipeline continues but the final Short gets silence-padded. Root cause unknown: either ScriptAgent emits too few narration words (<145 target) or Kokoro speaks faster than the 160 WPM budget assumes. Investigation steps: (1) word-count the failing ScriptAgent output, (2) measure actual Kokoro WPM on a known-length script, (3) decide between tightening the ScriptAgent word-count contract or recalibrating the expected band.

**Requirements:** TBD
**Plans:** 0 plans

Plans:
- [ ] TBD (promote with /gsd-review-backlog when ready)

### Phase 999.2: wan2gp seed=-1 coerced to one random seed per run, not per clip (BACKLOG)

**Goal:** [Captured for future planning] wan2gp's `wgp.py` converts `seed=-1` to a fixed random seed once per process instead of re-randomizing per clip, so all clips of a single produce() run share the same seed. Evidence from 2026-04-18 verify runs: run1 orphan MP4s all tagged `seed946402580`, run2 orphans all tagged `seed676494472`. Cosmetic only — affects visual variety across the 9 scenes but not correctness or SC compliance. Fix options: (1) pass an explicit per-clip random seed from `Wan2gpClient.generate_clip()` instead of `-1`, (2) upstream patch to wgp.py's seed handling. Prefer option 1 (no upstream dependency).

**Requirements:** TBD
**Plans:** 0 plans

Plans:
- [ ] TBD (promote with /gsd-review-backlog when ready)
