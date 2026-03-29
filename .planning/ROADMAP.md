# Roadmap: YTAgent

## Overview

YTAgent delivers an autonomous YouTube Shorts production pipeline in 6 phases, progressing from foundational infrastructure through each pipeline stage (research, script, audio+video, SEO+thumbnails) to a human approval gate. Each phase produces verifiable output that feeds the next. The end state is a complete local pipeline where a user can trigger topic research, watch the system produce a fully packaged video, review it in a browser, and approve or reject it -- all at $0 operating cost using fallback mode.

## Phases

**Phase Numbering:**
- Integer phases (1, 2, 3): Planned milestone work
- Decimal phases (2.1, 2.2): Urgent insertions (marked with INSERTED)

Decimal phases appear between their surrounding integers in numeric order.

- [x] **Phase 1: Infrastructure & Foundation** - Config, database, base agent, state machine, multi-channel architecture, project scaffolding (completed 2026-03-25)
- [ ] **Phase 2: Research Agent** - Competitor scraping, trend analysis, topic scoring, and ranked queue generation
- [x] **Phase 3: Script Agent** - Script generation with structural diversity enforcement, hook variation, and narrative arcs (completed 2026-03-27)
- [x] **Phase 4: Audio & Video Production** - Kokoro TTS voiceover, Whisper captioning, MoviePy video assembly in $0 fallback mode (completed 2026-03-28)
- [x] **Phase 5: SEO & Thumbnails** - SEO metadata generation and FLUX.1 thumbnail creation with Pillow post-processing (completed 2026-03-28)
- [ ] **Phase 6: Approval Gate** - Flask-based review UI with approve/reject/discard workflow and user feedback ratings

## Phase Details

### Phase 1: Infrastructure & Foundation
**Goal**: The project has a working skeleton -- config loads, database initializes, agents have a base class to extend, the state machine tracks pipeline stages, and multi-channel isolation works from day one
**Depends on**: Nothing (first phase)
**Requirements**: INFRA-01, INFRA-02, INFRA-03, INFRA-04, INFRA-05, INFRA-06, INFRA-07, INFRA-08, INFRA-09, INFRA-10, INFRA-11, INFRA-12, INFRA-13, INFRA-14, INFRA-15, INFRA-16
**Success Criteria** (what must be TRUE):
  1. Running the startup script validates Python version, espeak-ng, and ffmpeg with clear pass/fail messages for each
  2. A video record can be created in SQLite and transitioned through all pipeline states (QUEUED through PENDING_APPROVAL), with channel_id isolation preventing cross-channel data leakage
  3. BaseAgent subclass can make a Claude API call (or mock) with retry logic, and the call is logged with timestamp, token count, and cost to both the agent log file and api_costs.json
  4. The orchestrator can advance a video through pipeline stages one at a time, pausing at PENDING_APPROVAL
  5. File storage creates and respects channel-namespaced directories (data/{channel_id}/scripts/, renders/, thumbnails/, metadata/, logs/)
**Plans**: 3 plans

Plans:
- [x] 01-01-PLAN.md — Package scaffold, config system, startup checks, and channel-namespaced file storage
- [x] 01-02-PLAN.md — SQLite schema, pipeline state machine, and YouTube quota tracker
- [x] 01-03-PLAN.md — BaseAgent with mock/retry/logging, orchestrator skeleton, and entry point wiring

### Phase 2: Research Agent
**Goal**: The system can analyze competitors and trends to produce a ranked queue of documentary topics worth making videos about
**Depends on**: Phase 1
**Requirements**: RSCH-01, RSCH-02, RSCH-03, RSCH-04, RSCH-05, RSCH-06
**Success Criteria** (what must be TRUE):
  1. Research agent pulls metadata from top 20 competitor videos using yt-dlp and extracts titles, view counts, and publish dates
  2. Trending topics are discovered via pytrends with automatic fallback to yt-dlp search when pytrends fails, and all failures are logged with timestamps
  3. Topics are scored and ranked, producing a top-10 queue in data/{channel_id}/topic_queue.json that excludes previously covered topics
**Plans**: 3 plans

Plans:
- [x] 02-01-PLAN.md — Config extensions (competitors, research sections), schema update (topic_history keywords/video_id), research fixture
- [x] 02-02-PLAN.md — ResearchAgent implementation: scraping helpers, fallback chain, scoring formula, dedup, queue output
- [x] 02-03-PLAN.md — Unit tests for all RSCH requirements + wire ResearchAgent into Orchestrator

### Phase 3: Script Agent
**Goal**: The system generates YouTube Shorts scripts that vary in structure across videos, preventing the repetitive patterns that trigger YouTube's AI content detection
**Depends on**: Phase 2
**Requirements**: SCRP-01, SCRP-02, SCRP-03, SCRP-04, SCRP-05, SCRP-06, SCRP-07, SCRP-08
**Success Criteria** (what must be TRUE):
  1. Script agent takes the top topic from the queue and produces a script with narration at or under 145 words, including a pattern-interrupt hook, 3-act narrative arc, and closing CTA
  2. Hook style and narrative structure are logged to the structure_log table, and the agent enforces a different combination from the last 5 videos
  3. Script output includes B-roll direction notes for each line and is saved as structured JSON to data/{channel_id}/scripts/{topic_slug}.json
  4. Scripts that start with definitions, reuse recent hook styles, or lack narrative tension are automatically rejected and regenerated
**Plans**: 3 plans

Plans:
- [x] 03-01-PLAN.md — ScriptAgent class with tool_use generation, validation rules, diversity enforcement, and mock fixture
- [x] 03-02-PLAN.md — Unit tests for all SCRP-* requirements (15 test functions)
- [x] 03-03-PLAN.md — Wire ScriptAgent into Orchestrator at QUEUED->SCRIPTED stage + integration tests

### Phase 4: Audio & Video Production
**Goal**: A script goes in, a complete 50-60 second rendered video comes out -- with voiceover, captions, branded intro/outro, and visual variety -- all at $0 using MoviePy fallback mode
**Depends on**: Phase 3
**Requirements**: AUDO-01, AUDO-02, AUDO-03, VIDP-01, VIDP-02, VIDP-03, VIDP-04, VIDP-05, VIDP-06, VIDP-07, VIDP-08
**Success Criteria** (what must be TRUE):
  1. Kokoro TTS generates a WAV narration file from script text, and the output is validated for existence, non-zero size, and duration within expected range
  2. Whisper produces word-level caption timing from the generated audio, enabling synchronized subtitle overlays
  3. MoviePy assembles a 1080x1920 (9:16) video with synced audio, bold high-contrast captions in the bottom third, branded 2s intro and 3s outro with CTA
  4. Fallback mode generates visuals at $0: animated text on gradients, Ken Burns zoom-pan on FLUX.1-generated stills, and data visualizations -- with visual style varying between consecutive videos
  5. Output video passes validation (file size > 0, duration 50-60 seconds, audio track present) and exports to data/{channel_id}/renders/{topic_slug}.mp4
**Plans**: 3 plans

Plans:
- [x] 04-01-PLAN.md — Config, schema, assets, and ProductionAgent with audio pipeline + visual template system
- [x] 04-02-PLAN.md — Video assembly: caption clips, SFX mixing, scene compositing, produce() entry point with validation and export
- [x] 04-03-PLAN.md — Unit tests for all AUDO/VIDP requirements + wire ProductionAgent into Orchestrator

### Phase 5: SEO & Thumbnails
**Goal**: Every video gets algorithm-optimized metadata and a scroll-stopping thumbnail, completing the content package before human review
**Depends on**: Phase 4
**Requirements**: SEO-01, SEO-02, SEO-03, SEO-04, SEO-05, THMB-01, THMB-02, THMB-03, THMB-04, THMB-05
**Success Criteria** (what must be TRUE):
  1. SEO agent analyzes top 10 competitor videos on the same topic and generates 2 curiosity-gap title variants (each under 70 characters), a keyword-rich description with optimized first 150 characters, 15 tags, and 3 Shorts hashtags
  2. Metadata is saved as structured JSON to data/{channel_id}/metadata/{topic_slug}.json
  3. Thumbnail agent generates a FLUX.1-schnell image from a prompt derived from the titles and script, then Pillow adds a 3-5 word bold text overlay with stroke/shadow that is readable at mobile thumbnail size (120x68 px)
  4. Thumbnail is saved to data/{channel_id}/thumbnails/{topic_slug}.png at 1280x720 resolution
**Plans**: 2 plans

Plans:
- [x] 05-01-PLAN.md — State machine refactor (remove THUMBNAILED), SeoThumbnailAgent implementation with fixture, orchestrator wiring
- [x] 05-02-PLAN.md — Unit tests for all SEO/THMB requirements + full suite verification

### Phase 6: Approval Gate
**Goal**: The user can review every aspect of a produced video in the browser and approve, reject with feedback, or discard it -- with quality ratings that feed back into future content generation
**Depends on**: Phase 5
**Requirements**: APPR-01, APPR-02, APPR-03, APPR-04, APPR-05, APPR-06, APPR-07, APPR-08
**Success Criteria** (what must be TRUE):
  1. Flask server at localhost displays the complete video package: playable video, both title variants, editable description, thumbnail preview, and full script text
  2. User can approve (advances pipeline state, logs selected title), reject with written feedback (re-queues to specified stage), or discard (removes video from pipeline entirely)
  3. User must rate hook strength, retention potential, and uniqueness (each 1-10) before approving, and these ratings are stored in the DB linked to the video record
  4. Stored ratings are injected into future agent context (script agent, SEO agent) to guide quality improvements over time
  5. Desktop notification (plyer popup with terminal bell fallback) alerts the user when a video is ready for review
**Plans**: 2 plans

Plans:
- [ ] 06-01-PLAN.md — DB schema extensions, Flask app with routes/templates per UI-SPEC, byte-range media serving, notification helper
- [ ] 06-02-PLAN.md — Tests for all APPR requirements, agent context injection (ratings + feedback), orchestrator wiring

## Progress

**Execution Order:**
Phases execute in numeric order: 1 -> 2 -> 3 -> 4 -> 5 -> 6

| Phase | Plans Complete | Status | Completed |
|-------|----------------|--------|-----------|
| 1. Infrastructure & Foundation | 3/3 | Complete   | 2026-03-25 |
| 2. Research Agent | 2/3 | In Progress|  |
| 3. Script Agent | 3/3 | Complete   | 2026-03-27 |
| 4. Audio & Video Production | 3/3 | Complete   | 2026-03-28 |
| 5. SEO & Thumbnails | 2/2 | Complete   | 2026-03-28 |
| 6. Approval Gate | 0/2 | Not started | - |
