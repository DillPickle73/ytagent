# YTAgent -- Autonomous YouTube Channel Manager

## What This Is

A fully autonomous Python-based multi-agent system that runs a faceless AI-generated documentary YouTube channel. The system handles the complete local pipeline from trending topic research through script writing, AI video production, SEO optimization, and human approval -- built for YouTube Shorts with fully local inference (Gemma 4 for LLM, LTX-2 for video generation) at $0 operating cost.

## Core Value

The system must produce content that YouTube's algorithm treats as authentic, human-directed content -- not AI slop. YouTube compliance and content quality are non-negotiable; every design decision prioritizes channel longevity over output volume.

## Current Milestone: v2.0 Local-First Pipeline

**Goal:** Migrate the entire agent pipeline from cloud APIs (Anthropic Claude + fal.ai) to fully local inference (Gemma 4 via LM Studio + LTX-2 via wan2gp), achieving $0 production cost with AI-quality video output.

**Target features:**
- LLM backend migration: Replace Anthropic SDK with OpenAI-compatible SDK targeting LM Studio (Gemma 4), using structured output (JSON Schema) instead of tool_use
- AI video clip generation: Replace static Pillow/FLUX.1 stills with LTX-2 video clips via wan2gp Python API
- Sequential VRAM orchestration: Automated model handoff between Gemma 4 and LTX-2
- Config & dependency updates: New config sections, updated deps, 720x1280 resolution

## Current State

**Shipped:** v1.0 MVP (2026-03-31)
**Codebase:** 13,772 LOC Python across 6 agents, orchestrator, SQLite state machine, Flask approval UI
**Tech stack:** Python 3.11, Anthropic SDK, Kokoro TTS, MoviePy 2.x, Whisper, Pillow, Flask, SQLite

The full local pipeline works end-to-end in mock/fallback mode:
1. ResearchAgent scrapes competitors via yt-dlp + pytrends, scores and ranks topics
2. ScriptAgent generates structurally diverse scripts via Claude tool_use (5 hook styles x 3 arcs)
3. ProductionAgent renders 1080x1920 video with TTS voiceover, Whisper captions, visual templates
4. SeoThumbnailAgent generates metadata + FLUX.1 thumbnails with Pillow fallback
5. Flask approval gate with video preview, approve/reject/discard, quality ratings feedback loop

## Requirements

### Validated

- Multi-channel architecture: all agents accept channel_id, DB tables include channel_id, file storage namespaced by channel -- v1.0
- SQLite state machine tracking video pipeline stages (QUEUED through PENDING_APPROVAL) -- v1.0
- YouTube API quota tracker with daily limit enforcement -- v1.0
- Claude API integration via Anthropic SDK (mock-aware, with retry + cost tracking) -- v1.0
- Topic research using yt-dlp competitor scraping + pytrends with fallback chain -- v1.0
- Script generation with structural diversity enforcement (hook styles, narrative arcs, combo dedup, tension validation) -- v1.0
- Kokoro TTS local voiceover generation with espeak-ng phonemizer and mock fallback -- v1.0
- MoviePy video assembly with karaoke captions (Whisper), visual templates (Pillow), SFX intro, CTA outro -- v1.0
- MoviePy-only fallback production mode ($0 operation when USE_AI_VIDEO=False) -- v1.0
- SEO metadata generation (2 title variants, description, 15 tags, 3 hashtags) via Claude tool_use -- v1.0
- Thumbnail generation via FLUX.1-schnell with Pillow dark-gradient fallback at 1280x720 -- v1.0
- Flask-based approval UI with approve/reject/discard workflow, byte-range video serving, and dark-theme Jinja2 templates -- v1.0
- User feedback ratings (hook/retention/uniqueness 1-10) stored in DB, injected into future agent prompts -- v1.0
- Desktop notification (plyer popup + terminal bell fallback) when video reaches approval stage -- v1.0

### Active

- [ ] YouTube upload with private->public privacy flow + AI disclosure label
- [ ] OAuth setup script with browser-based consent flow + automatic token refresh
- [ ] APScheduler orchestration (video cycles, research refresh, competitor analysis)
- [ ] Chat mode for user directives (topic focus, queue override, status review)
- [ ] Analytics agent with pre-YPP and post-YPP modes
- [ ] Competitor analyst agent (weekly reports)
- [ ] Performance feedback loop (after 10 videos, insights feed back into agents)
- [ ] wan2gp/LTX-2 integration for AI-generated video clips (local production mode)
- [ ] LM Studio/Gemma 4 backend replacing Anthropic Claude for all LLM tasks
- [ ] Sequential VRAM orchestration (LLM tasks → video generation handoff)
- [ ] Resolution migration to 720x1280 for local video generation

### Out of Scope

- Multi-platform posting (TikTok, Instagram Reels) -- design for extensibility but don't build yet
- Long-form video pipeline (8-15 min) -- extendable later after YPP thresholds
- A/B testing of titles/thumbnails -- requires published videos + analytics data
- Mobile app or web dashboard -- CLI + local Flask approval UI only
- Real-time chat or live streaming features
- Docker containerization -- native Windows per user preference

## Context

**Niche:** Documentary-style storytelling -- money psychology, AI disruption, controversial business histories, financial crime. Think Coffeezilla meets Cold Fusion.

**Format:** YouTube Shorts (<=60 seconds). 3-4 per week during growth phase. Scale to long-form after YPP.

**Revenue strategy:** AdSense foundation + affiliate links from day one. Sponsorship outreach after 10K subscribers.

**YouTube compliance is critical:** YouTube removed 16 channels with 35M combined subscribers in January 2026 for "inauthentic content." Built-in safeguards: structural variation enforcement, editorial voice requirements, visual diversity, conservative upload cadence, mandatory AI disclosure labels.

**Environment:** Windows 11 native. Python >=3.10, <3.13. System deps: espeak-ng (Windows build), ffmpeg (Windows build). No API keys set up yet -- all initial dev/testing at $0 using MoviePy fallback mode.

**Architecture:** Each agent is a Python class in `agents/` calling Claude API directly via Anthropic SDK. Orchestrator coordinates via SQLite-backed state machine. Config via `config.yaml`, secrets via `.env`. Multi-channel architecture: all agents accept `channel_id`, DB tables scoped by channel, file storage namespaced under `data/{channel_id}/`.

## Constraints

- **YouTube API quota**: 10,000 units/day. uploads = 1,600 units each. Max ~6 uploads/day. Managed by quota_tracker.py
- **Python version**: >=3.10, <3.13 (Kokoro TTS requirement)
- **Video format**: 1080x1920 (9:16), <=60 seconds for Shorts algorithm boost
- **Script length**: <=145 words narration (55s at 160 WPM, leaving 5s for intro/outro)
- **Cost**: Dev/testing must be $0 (MoviePy fallback, no AI video). Production: ~$1.74/video for AI clips
- **Upload cadence**: 3-4 Shorts/week max. No aggressive daily posting from new channel
- **Platform**: Windows 11 native (espeak-ng Windows build, ffmpeg Windows build)

## Key Decisions

| Decision | Rationale | Outcome |
|----------|-----------|---------|
| Python-based (not Node.js) | Spec requirement; rich ML/video ecosystem (moviepy, whisper, kokoro) | Good -- all deps work |
| Claude API via Anthropic SDK | Direct API calls per agent, not framework-mediated | Good -- clean tool_use pattern |
| Kokoro TTS over cloud TTS | Zero cost, runs locally, high quality | Good -- works in mock mode |
| MoviePy 2.x fallback mode | Must be fully testable at $0 before spending on fal.ai | Good -- full pipeline at $0 |
| Shorts-first strategy | Algorithm pushes Shorts harder; lower production cost; faster iteration | Pending -- needs real uploads |
| Human approval gate | Non-negotiable quality control before any video goes public | Good -- Flask UI works well |
| Native Windows (not WSL/Docker) | User preference for simpler setup | Good -- no issues |
| Combined SEO+Thumbnail agent | One Claude call for all metadata + thumbnail prompt | Good -- reduced API cost |
| Multi-channel from day one | All agents accept channel_id, DB scoped, files namespaced | Good -- no refactoring needed later |
| tool_use for structured output | Claude returns JSON via tool_use, not free-form text | Good -- reliable parsing |
| Local-first LLM (v2.0) | Gemma 4 via LM Studio replaces Anthropic Claude; $0 cost, no API keys needed | Pending |
| Local video generation (v2.0) | LTX-2 via wan2gp replaces fal.ai Kling; local GPU, $0 cost | Pending |
| Structured output over tool_use (v2.0) | JSON Schema via response_format more reliable than function calling on local models | Pending |
| Sequential VRAM (v2.0) | Run LLM tasks first, unload, then video generation; avoids OOM on consumer GPUs | Pending |

## Evolution

This document evolves at phase transitions and milestone boundaries.

**After each phase transition** (via `/gsd:transition`):
1. Requirements invalidated? -> Move to Out of Scope with reason
2. Requirements validated? -> Move to Validated with phase reference
3. New requirements emerged? -> Add to Active
4. Decisions to log? -> Add to Key Decisions
5. "What This Is" still accurate? -> Update if drifted

**After each milestone** (via `/gsd:complete-milestone`):
1. Full review of all sections
2. Core Value check -- still the right priority?
3. Audit Out of Scope -- reasons still valid?
4. Update Context with current state

---
*Last updated: 2026-04-08 after v2.0 milestone start*
