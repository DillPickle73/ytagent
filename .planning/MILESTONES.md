# Milestones

## v1.0 MVP (Shipped: 2026-03-31)

**Phases completed:** 6 phases, 16 plans, 109 commits
**Timeline:** 8 days (2026-03-23 to 2026-03-31)
**Python LOC:** 13,772

**Key accomplishments:**

- Infrastructure foundation with multi-channel architecture, SQLite state machine, BaseAgent with mock/retry/cost tracking, and channel-namespaced file storage
- Research agent with yt-dlp competitor scraping, pytrends fallback chain, weighted topic scoring (0.30/0.25/0.20/0.15/0.10), and keyword dedup
- Script agent with Claude tool_use structured output, 5 hook styles x 3 narrative arcs diversity enforcement, and automatic self-rejection rules
- Audio/video production with Kokoro TTS, Whisper captions, MoviePy assembly, Ken Burns visual templates, and $0 fallback mode
- SEO metadata generation (2 title variants, descriptions, tags, hashtags) and FLUX.1-schnell thumbnail generation with Pillow fallback
- Flask approval gate with video preview, approve/reject/discard workflow, quality ratings, and desktop notifications

**Known gaps:**

- APPR-08 (partial): Ratings stored and injected into agent context, but full feedback-guided improvement loop requires production data to validate

**Archives:** [v1.0-ROADMAP.md](milestones/v1.0-ROADMAP.md), [v1.0-REQUIREMENTS.md](milestones/v1.0-REQUIREMENTS.md)

---
