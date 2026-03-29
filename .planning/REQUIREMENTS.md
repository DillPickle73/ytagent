# Requirements: YTAgent

**Defined:** 2026-03-23
**Core Value:** Produce content that YouTube's algorithm treats as authentic, human-directed content — not AI slop

## v1 Requirements

Requirements for Milestone 1 (local pipeline: research → script → production → SEO → thumbnail → approval). No YouTube upload.

### Infrastructure

- [x] **INFRA-01**: System validates Python version (>=3.10, <3.13), espeak-ng, and ffmpeg at startup with clear error messages
- [x] **INFRA-02**: Config system loads settings from config.yaml and secrets from .env via python-dotenv
- [x] **INFRA-03**: SQLite database initializes with videos, structure_log, metrics, and topic_history tables
- [x] **INFRA-04**: Pipeline state machine tracks video through QUEUED → SCRIPTED → PRODUCED → THUMBNAILED → SEO_DONE → PENDING_APPROVAL states
- [x] **INFRA-05**: Failed states (FAILED_{STAGE}) capture error details and support retry (up to 2 times)
- [x] **INFRA-06**: BaseAgent class calls Claude API via Anthropic SDK with configurable model, system prompt, max_tokens, and tools
- [x] **INFRA-07**: BaseAgent implements automatic retry with exponential backoff (2s → 4s → 8s) on transient errors
- [x] **INFRA-08**: Every API call is logged to data/logs/{agent_name}.log with timestamp, tokens used, and cost estimate
- [x] **INFRA-09**: API cost tracking appends to data/api_costs.json after each Claude call
- [x] **INFRA-10**: YouTube API quota tracker exposes can_afford(), spend(), get_remaining() with daily reset at midnight PT
- [x] **INFRA-11**: Orchestrator skeleton processes one video at a time through the pipeline, pausing at PENDING_APPROVAL
- [x] **INFRA-12**: Project directory structure matches spec (agents/, tools/, data/, tests/)
- [x] **INFRA-13**: All DB tables include channel_id column for multi-channel isolation
- [x] **INFRA-14**: All agents accept channel_id parameter and operate within that channel's context
- [x] **INFRA-15**: File storage namespaced by channel (data/{channel_id}/scripts/, renders/, thumbnails/, metadata/, logs/)
- [x] **INFRA-16**: Single-channel default behavior when only one channel configured; scales to multiple without refactoring

### Research

- [x] **RSCH-01**: Research agent uses yt-dlp to pull metadata from top 20 competitor videos in niche
- [x] **RSCH-02**: Research agent uses pytrends for trending queries with fallback chain (yt-dlp search → YouTube API search.list as last resort)
- [x] **RSCH-03**: Topics are scored on trend velocity, competitor view count, content gap, and CPM-friendly keywords
- [x] **RSCH-04**: Research agent cross-references against published_topics.json to avoid repeating covered topics
- [x] **RSCH-05**: Research agent outputs ranked topic queue (top 10) to data/topic_queue.json
- [x] **RSCH-06**: All pytrends failures are logged to data/logs/research.log with timestamps

### Script

- [x] **SCRP-01**: Script agent takes #1 topic from queue and writes a ≤60s Short script (≤145 words narration)
- [x] **SCRP-02**: Scripts include a 3-5 second pattern-interrupt hook (rotating among 5 styles: shocking stat, question, bold claim, mini-story, controversy)
- [x] **SCRP-03**: Scripts follow a 3-act narrative arc (setup → conflict → resolution) with editorial stance
- [x] **SCRP-04**: Scripts include strong CTA in final 5 seconds
- [x] **SCRP-05**: Script agent queries last 5 videos' structures from DB and enforces a different combination
- [x] **SCRP-06**: Hook style and narrative structure are logged to structure_log table for diversity tracking
- [x] **SCRP-07**: Script output includes B-roll direction notes for each line, saved to data/scripts/{topic_slug}.json
- [x] **SCRP-08**: Script agent rejects scripts that start with definitions, reuse recent hook styles, or lack narrative tension

### Audio

- [x] **AUDO-01**: Kokoro TTS generates narration audio as WAV from script text with configurable voice
- [x] **AUDO-02**: Whisper auto-transcribes the generated audio for word-level caption timing
- [x] **AUDO-03**: Audio output is validated (file exists, >0 bytes, duration within expected range)

### Video Production

- [x] **VIDP-01**: MoviePy assembles final video at 1080x1920 (9:16) syncing audio to visual timeline
- [x] **VIDP-02**: Captions from Whisper transcript are rendered as bold, high-contrast, bottom-third text overlays
- [x] **VIDP-03**: Branded intro (2s) and outro with CTA (3s) are added to every video
- [x] **VIDP-04**: MoviePy-only fallback mode ($0) generates visuals: animated text on gradient backgrounds, Ken Burns zoom-pan on stills, data visualizations
- [x] **VIDP-05**: FLUX.1-schnell generates scene stills via HuggingFace free API for Ken Burns treatment in fallback mode
- [x] **VIDP-06**: Visual style varies per video (no two consecutive videos use same visual template)
- [x] **VIDP-07**: Output video is validated: file size > 0, duration 50-60 seconds, audio track present
- [x] **VIDP-08**: Video exports to data/renders/{topic_slug}.mp4

### SEO & Metadata

- [x] **SEO-01**: SEO agent analyzes top 10 competitor videos on same topic via yt-dlp
- [x] **SEO-02**: SEO agent generates 2 title variants (curiosity-gap style, ≤70 chars each)
- [x] **SEO-03**: SEO agent generates keyword-rich description (first 150 chars optimized for search) with hashtags
- [x] **SEO-04**: SEO agent generates 15 tags (mix of broad niche + specific topic) and 3 Shorts hashtags
- [x] **SEO-05**: Metadata output saved to data/metadata/{topic_slug}.json

### Thumbnails

- [x] **THMB-01**: Thumbnail agent generates a detailed image prompt from titles and script summary
- [x] **THMB-02**: FLUX.1-schnell generates 1280x720 thumbnail image via HuggingFace free API
- [x] **THMB-03**: Pillow post-processing adds 3-5 word title text overlay (large, bold, high contrast with stroke/shadow)
- [x] **THMB-04**: Thumbnail text is readable at mobile thumbnail size (120x68 px preview)
- [x] **THMB-05**: Thumbnail saved to data/thumbnails/{topic_slug}.png

### Approval Gate

- [x] **APPR-01**: Flask server starts at localhost:{approval_port} displaying video package for review
- [x] **APPR-02**: Approval UI shows: video player (local file), both title variants, editable description, thumbnail, script text
- [x] **APPR-03**: Approve button advances pipeline state and logs selected title to DB
- [x] **APPR-04**: Reject button saves written feedback and re-queues video to specified pipeline stage
- [x] **APPR-05**: Discard button kills the video entirely without re-queuing
- [x] **APPR-06**: Terminal notification alerts user when approval is ready (plyer desktop popup with terminal bell fallback)
- [x] **APPR-07**: Approval UI requires user to rate video before publishing: hook strength (1-10), retention potential (1-10), uniqueness (1-10)
- [ ] **APPR-08**: Ratings stored in DB linked to video record and injected into future agent context to guide improvements

## v2 Requirements

Deferred to Milestone 2. Tracked but not in current roadmap.

### YouTube Integration

- **YTUB-01**: OAuth setup script with browser-based consent flow
- **YTUB-02**: Video upload as private with AI disclosure label
- **YTUB-03**: Privacy update (private → public) on approval
- **YTUB-04**: Automatic token refresh with re-auth fallback

### Analytics & Feedback

- **ANLT-01**: Analytics agent pulls basic metrics via YouTube Data API v3 (pre-YPP mode)
- **ANLT-02**: Competitor analyst agent produces weekly reports from yt-dlp data
- **ANLT-03**: Performance feedback loop injects insights into agent prompts after 10 videos
- **ANLT-04**: Performance summary generation (data/insights/performance_summary.json)

### AI Video Production

- **AIVD-01**: fal.ai Kling integration for AI-generated video clips
- **AIVD-02**: Graceful fallback from fal.ai to MoviePy when USE_AI_VIDEO=False

### Orchestration

- **ORCH-01**: APScheduler with recurring jobs (research every 48h, competitor weekly)
- **ORCH-02**: Chat mode for user directives (topic focus, queue override, status review)
- **ORCH-03**: Directive propagation to affected agents with expiry

## Out of Scope

| Feature | Reason |
|---------|--------|
| Multi-platform posting (TikTok, Reels) | Design for extensibility but don't build — YouTube-first strategy |
| Long-form video pipeline (8-15 min) | Requires YPP thresholds; extend script-agent later |
| A/B testing of titles/thumbnails | Requires published videos + analytics; Milestone 2+ |
| Mobile app or web dashboard | CLI + local Flask UI is sufficient for solo operator |
| Real-time chat or live streaming | Not part of content production pipeline |
| Docker containerization | Native Windows per user preference; no deployment complexity needed |
| LangChain/CrewAI agent framework | Direct Anthropic SDK is simpler and sufficient |

## Traceability

Which phases cover which requirements. Updated during roadmap creation.

| Requirement | Phase | Status |
|-------------|-------|--------|
| INFRA-01 | Phase 1 | Complete |
| INFRA-02 | Phase 1 | Complete |
| INFRA-03 | Phase 1 | Complete |
| INFRA-04 | Phase 1 | Complete |
| INFRA-05 | Phase 1 | Complete |
| INFRA-06 | Phase 1 | Complete |
| INFRA-07 | Phase 1 | Complete |
| INFRA-08 | Phase 1 | Complete |
| INFRA-09 | Phase 1 | Complete |
| INFRA-10 | Phase 1 | Complete |
| INFRA-11 | Phase 1 | Complete |
| INFRA-12 | Phase 1 | Complete |
| INFRA-13 | Phase 1 | Complete |
| INFRA-14 | Phase 1 | Complete |
| INFRA-15 | Phase 1 | Complete |
| INFRA-16 | Phase 1 | Complete |
| RSCH-01 | Phase 2 | Complete |
| RSCH-02 | Phase 2 | Complete |
| RSCH-03 | Phase 2 | Complete |
| RSCH-04 | Phase 2 | Complete |
| RSCH-05 | Phase 2 | Complete |
| RSCH-06 | Phase 2 | Complete |
| SCRP-01 | Phase 3 | Complete |
| SCRP-02 | Phase 3 | Complete |
| SCRP-03 | Phase 3 | Complete |
| SCRP-04 | Phase 3 | Complete |
| SCRP-05 | Phase 3 | Complete |
| SCRP-06 | Phase 3 | Complete |
| SCRP-07 | Phase 3 | Complete |
| SCRP-08 | Phase 3 | Complete |
| AUDO-01 | Phase 4 | Complete |
| AUDO-02 | Phase 4 | Complete |
| AUDO-03 | Phase 4 | Complete |
| VIDP-01 | Phase 4 | Complete |
| VIDP-02 | Phase 4 | Complete |
| VIDP-03 | Phase 4 | Complete |
| VIDP-04 | Phase 4 | Complete |
| VIDP-05 | Phase 4 | Complete |
| VIDP-06 | Phase 4 | Complete |
| VIDP-07 | Phase 4 | Complete |
| VIDP-08 | Phase 4 | Complete |
| SEO-01 | Phase 5 | Complete |
| SEO-02 | Phase 5 | Complete |
| SEO-03 | Phase 5 | Complete |
| SEO-04 | Phase 5 | Complete |
| SEO-05 | Phase 5 | Complete |
| THMB-01 | Phase 5 | Complete |
| THMB-02 | Phase 5 | Complete |
| THMB-03 | Phase 5 | Complete |
| THMB-04 | Phase 5 | Complete |
| THMB-05 | Phase 5 | Complete |
| APPR-01 | Phase 6 | Complete |
| APPR-02 | Phase 6 | Complete |
| APPR-03 | Phase 6 | Complete |
| APPR-04 | Phase 6 | Complete |
| APPR-05 | Phase 6 | Complete |
| APPR-06 | Phase 6 | Complete |
| APPR-07 | Phase 6 | Complete |
| APPR-08 | Phase 6 | Pending |

**Coverage:**
- v1 requirements: 51 total
- Mapped to phases: 51
- Unmapped: 0 ✓

---
*Requirements defined: 2026-03-23*
*Last updated: 2026-03-24 after adding multi-channel support + user feedback ratings from spec*
