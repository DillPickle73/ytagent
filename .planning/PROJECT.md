# YTAgent — Autonomous YouTube Channel Manager

## What This Is

A fully autonomous Python-based multi-agent system that runs a faceless AI-generated documentary YouTube channel. The system handles the complete pipeline from trending topic research through script writing, video production, SEO optimization, and publishing — with a human approval gate before anything goes live. Built for YouTube Shorts (≤60 seconds) during the growth phase, designed to scale into long-form content after reaching monetization thresholds.

## Core Value

The system must produce content that YouTube's algorithm treats as authentic, human-directed content — not AI slop. YouTube compliance and content quality are non-negotiable; every design decision prioritizes channel longevity over output volume.

## Requirements

### Validated

- [x] Multi-channel architecture: all agents accept channel_id, DB tables include channel_id, file storage namespaced by channel (data/{channel_id}/*) — *Validated in Phase 1: Infrastructure Foundation*
- [x] SQLite state machine tracking video pipeline stages — *Validated in Phase 1*
- [x] YouTube API quota tracker with daily limit enforcement — *Validated in Phase 1*
- [x] Claude API integration via Anthropic SDK (mock-aware, with retry) — *Validated in Phase 1*
- [x] Script generation with structural diversity enforcement (hook styles, narrative arcs, combo dedup, tension validation) — *Validated in Phase 3: Script Agent*
- [x] Kokoro TTS local voiceover generation with espeak-ng phonemizer and mock fallback — *Validated in Phase 4: Audio-Video Production*
- [x] MoviePy video assembly with karaoke captions (Whisper), visual templates (Pillow), SFX intro, CTA outro — *Validated in Phase 4: Audio-Video Production*
- [x] MoviePy-only fallback production mode ($0 operation when USE_AI_VIDEO=False) — *Validated in Phase 4: Audio-Video Production*
- [x] SEO metadata generation (2 title variants, description, 15 tags, 3 hashtags) via Claude tool_use — *Validated in Phase 5: SEO & Thumbnails*
- [x] Thumbnail generation via FLUX.1-schnell with Pillow dark-gradient fallback at 1280x720 — *Validated in Phase 5: SEO & Thumbnails*
- [x] Flask-based approval UI with approve/reject/discard workflow, byte-range video serving, and dark-theme Jinja2 templates — *Validated in Phase 6: Approval Gate*
- [x] User feedback ratings (hook/retention/uniqueness 1-10) required before approval, stored in DB, injected into future agent prompts — *Validated in Phase 6: Approval Gate*
- [x] Desktop notification (plyer popup + terminal bell fallback) when video reaches approval stage — *Validated in Phase 6: Approval Gate*

### Active

- [ ] Multi-agent pipeline: research → script → production → SEO → thumbnail → approval → publish
- [x] Multi-channel architecture *(see Validated)*
- [x] Claude API integration *(see Validated)*
- [x] Topic research using yt-dlp competitor scraping + pytrends with fallback chain — *Validated in Phase 2: Research Agent*
- [x] Script generation with structural diversity enforcement *(see Validated)*
- [x] Kokoro TTS local voiceover generation *(see Validated)*
- [x] MoviePy video assembly with captions *(see Validated)*
- [x] MoviePy-only fallback production mode *(see Validated)*
- [x] SEO metadata generation (titles, descriptions, tags, hashtags) — *Validated in Phase 5: SEO & Thumbnails*
- [x] Thumbnail generation via FLUX.1-schnell (HuggingFace free API) + Pillow post-processing — *Validated in Phase 5: SEO & Thumbnails*
- [x] Flask-based approval UI showing video, titles, description, thumbnail, approve/reject/discard *(see Validated)*
- [x] User feedback ratings in approval UI (hook strength, retention potential, uniqueness 1-10) stored in DB and injected into future agent context *(see Validated)*
- [x] SQLite state machine *(see Validated)*
- [x] YouTube API quota tracker *(see Validated)*
- [ ] Orchestrator with APScheduler (video cycles, research refresh, competitor analysis, analytics)
- [ ] Chat mode for user directives (topic focus, queue override, status review)
- [ ] YouTube upload with private→public privacy flow + AI disclosure label
- [ ] Analytics agent with pre-YPP and post-YPP modes
- [ ] Competitor analyst agent (weekly reports)
- [ ] Performance feedback loop (after 10 videos, insights feed back into agents)
- [ ] fal.ai Kling integration for AI-generated video clips (production mode)

### Out of Scope

- Multi-platform posting (TikTok, Instagram Reels) — design for extensibility but don't build yet
- Long-form video pipeline (8-15 min) — extendable later after YPP thresholds
- A/B testing of titles/thumbnails — design approval-agent for future support
- Mobile app or web dashboard — CLI + local Flask approval UI only
- Real-time chat or live streaming features

## Context

**Niche:** Documentary-style storytelling — money psychology, AI disruption, controversial business histories, financial crime. Think Coffeezilla meets Cold Fusion.

**Format:** YouTube Shorts (≤60 seconds). 3-4 per week during growth phase. Scale to long-form after YPP.

**Revenue strategy:** AdSense foundation + affiliate links from day one. Sponsorship outreach after 10K subscribers.

**YouTube compliance is critical:** YouTube removed 16 channels with 35M combined subscribers in January 2026 for "inauthentic content." Built-in safeguards: structural variation enforcement, editorial voice requirements, visual diversity, conservative upload cadence, mandatory AI disclosure labels.

**Environment:** Windows 11 native. Python >=3.10, <3.13. System deps: espeak-ng (Windows build), ffmpeg (Windows build). No API keys set up yet — all initial dev/testing at $0 using MoviePy fallback mode.

**Architecture:** Each agent is a Python class in `agents/` calling Claude API directly via Anthropic SDK. Orchestrator coordinates via SQLite-backed state machine. Config via `config.yaml`, secrets via `.env`. Multi-channel architecture: all agents accept `channel_id`, DB tables scoped by channel, file storage namespaced under `data/{channel_id}/`. Single-channel is the default, but the system scales to multiple channels without refactoring.

**Milestone 1 scope:** Phases 1-6 (research → script → production → SEO → thumbnail → local approval UI). No YouTube upload, no analytics, no AI video generation. Full local pipeline testable at $0. All 6 phases complete — full pipeline from topic research through script, audio/video production, SEO metadata, thumbnails, to human approval gate with quality feedback loop.

## Constraints

- **YouTube API quota**: 10,000 units/day. uploads = 1,600 units each. Max ~6 uploads/day. Managed by quota_tracker.py
- **Python version**: >=3.10, <3.13 (Kokoro TTS requirement)
- **Video format**: 1080x1920 (9:16), ≤60 seconds for Shorts algorithm boost
- **Script length**: ≤145 words narration (55s at 160 WPM, leaving 5s for intro/outro)
- **Cost**: Dev/testing must be $0 (MoviePy fallback, no AI video). Production: ~$1.74/video for AI clips
- **Upload cadence**: 3-4 Shorts/week max. No aggressive daily posting from new channel
- **Platform**: Windows 11 native (espeak-ng Windows build, ffmpeg Windows build)
- **No API keys yet**: All development uses mock/fallback paths until keys are configured

## Key Decisions

| Decision | Rationale | Outcome |
|----------|-----------|---------|
| Python-based (not Node.js) | Spec requirement; rich ML/video ecosystem (moviepy, whisper, kokoro) | — Pending |
| Claude API via Anthropic SDK | Direct API calls per agent, not framework-mediated | — Pending |
| Kokoro TTS over cloud TTS | Zero cost, runs locally, high quality | — Pending |
| MoviePy fallback mode | Must be fully testable at $0 before spending on fal.ai | — Pending |
| Phases 1-3 first | Get to working local preview before YouTube integration | — Pending |
| Native Windows (not WSL/Docker) | User preference for simpler setup | — Pending |
| Shorts-first strategy | Algorithm pushes Shorts harder; lower production cost; faster iteration | — Pending |
| Human approval gate | Non-negotiable quality control before any video goes public | — Pending |

## Evolution

This document evolves at phase transitions and milestone boundaries.

**After each phase transition** (via `/gsd:transition`):
1. Requirements invalidated? → Move to Out of Scope with reason
2. Requirements validated? → Move to Validated with phase reference
3. New requirements emerged? → Add to Active
4. Decisions to log? → Add to Key Decisions
5. "What This Is" still accurate? → Update if drifted

**After each milestone** (via `/gsd:complete-milestone`):
1. Full review of all sections
2. Core Value check — still the right priority?
3. Audit Out of Scope — reasons still valid?
4. Update Context with current state

---
*Last updated: 2026-03-30 after Phase 6 completion (Milestone 1 complete)*
