<!-- GSD:project-start source:PROJECT.md -->
## Project

**YTAgent — Autonomous YouTube Channel Manager**

A fully autonomous Python-based multi-agent system that runs a faceless AI-generated documentary YouTube channel. The system handles the complete pipeline from trending topic research through script writing, video production, SEO optimization, and publishing — with a human approval gate before anything goes live. Built for YouTube Shorts (≤60 seconds) during the growth phase, designed to scale into long-form content after reaching monetization thresholds.

**Core Value:** The system must produce content that YouTube's algorithm treats as authentic, human-directed content — not AI slop. YouTube compliance and content quality are non-negotiable; every design decision prioritizes channel longevity over output volume.

### Constraints

- **YouTube API quota**: 10,000 units/day. uploads = 1,600 units each. Max ~6 uploads/day. Managed by quota_tracker.py
- **Python version**: >=3.10, <3.13 (Kokoro TTS requirement)
- **Video format**: 720x1280 (9:16), ≤60 seconds for Shorts algorithm boost
- **Script length**: ≤145 words narration (55s at 160 WPM, leaving 5s for intro/outro)
- **Cost**: Dev/testing must be $0 (MoviePy fallback, no AI video). Production: ~$1.74/video for AI clips
- **Upload cadence**: 3-4 Shorts/week max. No aggressive daily posting from new channel
- **Platform**: Windows 11 native (espeak-ng Windows build, ffmpeg Windows build)
- **No API keys yet**: All development uses mock/fallback paths until keys are configured
<!-- GSD:project-end -->

<!-- GSD:stack-start source:research/STACK.md -->
## Technology Stack

## Recommended Stack
### Python Runtime
| Technology | Version | Purpose | Why | Confidence |
|------------|---------|---------|-----|------------|
| Python | 3.11.x | Runtime | Best balance: Kokoro requires <3.13, and 3.11 has the widest compatibility with ML libs (torch, whisper). 3.12 works but some native deps lag. 3.11 is the safe choice. | HIGH |
### Core Framework / Orchestration
| Technology | Version | Purpose | Why | Confidence |
|------------|---------|---------|-----|------------|
| anthropic | >=0.39.0 | Claude API SDK | Official SDK. Direct API calls per-agent as spec requires. Supports streaming, tool use, vision. | LOW (verify current) |
| APScheduler | 3.10.x | Job scheduling | Mature, SQLite job store built-in, cron-like triggers. v4 exists but is a rewrite with breaking changes -- stick with 3.x for stability. | MEDIUM |
| Flask | >=3.0 | Approval UI | Lightweight, perfect for local-only approval dashboard. No need for Django's ORM/admin overhead. | HIGH |
### Video Production
| Technology | Version | Purpose | Why | Confidence |
|------------|---------|---------|-----|------------|
| MoviePy | >=2.0 | Video assembly | v2.0 was a major rewrite (released late 2024). New API: cleaner, faster, better memory management. The project spec's $0 fallback mode depends entirely on this. | MEDIUM |
| ffmpeg | 7.x (system) | Video encoding backend | MoviePy delegates all encoding to ffmpeg. Must be on PATH. Use static Windows build from gyan.dev. | HIGH |
| Pillow | >=10.0 | Image processing | Thumbnail post-processing, text overlays, caption rendering. Rock-solid, no issues on Windows. | HIGH |
- `TextClip` now requires ImageMagick OR uses Pillow backend (prefer Pillow on Windows to avoid ImageMagick dependency)
- `CompositeVideoClip` API is similar but constructor args changed
- Duration/fps handling is more explicit
- Memory management improved (context managers)
### Audio / TTS
| Technology | Version | Purpose | Why | Confidence |
|------------|---------|---------|-----|------------|
| kokoro | >=0.3.0 | TTS voice generation | Zero-cost local TTS. High quality voices. Requires espeak-ng as phonemizer backend. Python <3.13 constraint comes from here. | LOW (verify current) |
| espeak-ng | 1.51+ (system) | Phonemizer backend for Kokoro | Required by Kokoro for text-to-phoneme conversion. Windows build available from GitHub releases. | MEDIUM |
| openai-whisper | >=20240930 | Speech-to-text for captions | Generates word-level timestamps for subtitle overlay. Use "base" or "small" model for Shorts (short audio = fast). | MEDIUM |
- `tiny` -- fastest, lowest quality. Fine for generating timestamps, not great for accuracy.
- `base` -- good balance for <=60s audio. ~1GB VRAM. Recommended.
- `small` -- better accuracy, ~2GB VRAM. Use if base produces bad captions.
- Do NOT use `medium` or `large` for Shorts -- overkill and slow.
### AI Video Generation (Production Mode)
| Technology | Version | Purpose | Why | Confidence |
|------------|---------|---------|-----|------------|
| fal-client | >=0.4.0 | fal.ai API client | Async Python client for Kling video generation. Pay-per-use, no subscription. | LOW (verify current) |
- Stock-style visuals from Pillow-generated graphics
- Text animations / kinetic typography
- Ken Burns effect on static images
- Caption overlays from Whisper timestamps
### Image Generation (Thumbnails)
| Technology | Version | Purpose | Why | Confidence |
|------------|---------|---------|-----|------------|
| huggingface-hub | >=0.20.0 | HuggingFace Inference API client | Free tier API for FLUX.1-schnell image generation. No local GPU needed. | MEDIUM |
| Pillow | >=10.0 | Thumbnail post-processing | Text overlay, branding, resize to YouTube thumbnail specs (1280x720). | HIGH |
### Research / Data
| Technology | Version | Purpose | Why | Confidence |
|------------|---------|---------|-----|------------|
| yt-dlp | >=2024.0 | YouTube scraping | Competitor channel analysis, trending topic research. Actively maintained fork of youtube-dl. Updates frequently to track YouTube changes. | MEDIUM |
| pytrends | >=4.9.0 | Google Trends API | Trending topic discovery. Unofficial API -- can break. Needs fallback chain. | MEDIUM |
| google-api-python-client | >=2.100.0 | YouTube Data API v3 | Upload, metadata, analytics. Official Google SDK. | MEDIUM |
| google-auth-oauthlib | >=1.0.0 | OAuth2 for YouTube API | Required for YouTube upload authentication. | HIGH |
### Database / State
| Technology | Version | Purpose | Why | Confidence |
|------------|---------|---------|-----|------------|
| sqlite3 | (stdlib) | Pipeline state machine | Built into Python. No server. Perfect for single-machine agent orchestration. Use WAL mode for concurrent reads. | HIGH |
### Supporting Libraries
| Library | Version | Purpose | When to Use | Confidence |
|---------|---------|---------|-------------|------------|
| pydantic | >=2.0 | Config validation, data models | Agent configs, API response parsing, pipeline state types | HIGH |
| python-dotenv | >=1.0 | Environment variables | Load .env for API keys, config overrides | HIGH |
| PyYAML | >=6.0 | Config file parsing | config.yaml for non-secret settings | HIGH |
| rich | >=13.0 | CLI output formatting | Status display, progress bars, agent logs | HIGH |
| pytest | >=8.0 | Testing | Unit + integration tests for each agent | HIGH |
| loguru | >=0.7 | Logging | Better than stdlib logging. Structured, colored, file rotation. | HIGH |
### System Dependencies (Not pip-installable)
| Dependency | Version | Install Method | Purpose |
|------------|---------|----------------|---------|
| ffmpeg | 7.x | Static build from gyan.dev, add to PATH | Video encoding/decoding |
| espeak-ng | 1.51+ | Windows installer from GitHub releases | Phonemizer backend for Kokoro TTS |
## Alternatives Considered
| Category | Recommended | Alternative | Why Not |
|----------|-------------|-------------|---------|
| TTS | Kokoro (local) | ElevenLabs API | Costs money. Spec requires $0 testing. Kokoro quality is good enough for Shorts. |
| TTS | Kokoro (local) | Coqui TTS | Project was archived/went commercial. Kokoro is the active open-source leader. |
| Video editing | MoviePy 2.x | FFmpeg direct (subprocess) | MoviePy provides compositing, text overlay, transitions. Raw ffmpeg requires complex filter graphs. |
| Video editing | MoviePy 2.x | OpenCV | OpenCV is for computer vision, not video editing. No audio support, no compositing. |
| Whisper | openai-whisper | faster-whisper | faster-whisper is 4x faster but verify CTranslate2 Windows compatibility first. Can swap later. |
| Whisper | openai-whisper | AssemblyAI / Deepgram | Cloud APIs cost money. Whisper is free and local. For <=60s audio, speed doesn't matter. |
| Scheduling | APScheduler 3.x | Celery | Celery requires Redis/RabbitMQ. Massive overkill for single-machine agent pipeline. |
| Scheduling | APScheduler 3.x | APScheduler 4.x | 4.x is async-native rewrite. Adds complexity for no benefit in this synchronous pipeline. |
| Web UI | Flask | FastAPI | Approval UI is simple forms + video preview. Flask is simpler. FastAPI's async/OpenAPI adds nothing here. |
| Web UI | Flask | Streamlit | Streamlit is for data dashboards, not approval workflows. Flask gives full control over the approval UX. |
| AI SDK | anthropic (direct) | LangChain | LangChain adds abstraction over direct API calls. Each agent calls Claude directly -- no chain needed. Less dependency, more control. |
| AI SDK | anthropic (direct) | CrewAI / AutoGen | Multi-agent frameworks add orchestration opinions. This project has its own orchestrator. Framework would fight the design. |
| Config | pydantic + YAML | dataclasses | Pydantic gives validation, serialization, .env support, and better error messages for free. |
| Logging | loguru | stdlib logging | loguru is simpler to configure, has colored output, structured logging, and file rotation out of the box. |
| Trends | pytrends | SerpAPI | SerpAPI costs money. pytrends is free (but fragile -- hence the fallback chain). |
## What NOT to Use
| Technology | Why Not |
|------------|---------|
| LangChain | Adds unnecessary abstraction. Direct Anthropic SDK calls are simpler, faster, and more debuggable. |
| Docker | Spec says Windows native. Docker adds complexity for a single-machine pipeline. |
| PostgreSQL | SQLite is sufficient for single-machine state management. No concurrent multi-process writes needed. |
| Redis | No distributed caching or message queue needed. APScheduler + SQLite handles job state. |
| Celery | Requires message broker. APScheduler is sufficient for scheduled jobs on one machine. |
| OpenCV for video editing | Wrong tool. OpenCV is for computer vision, not video compositing/editing. |
| ImageMagick | MoviePy 2.x can use Pillow for text rendering. ImageMagick is a pain to install on Windows. |
| torch (GPU mode) | For this project, CPU inference is fine. Whisper base model runs in seconds on CPU for 60s audio. Kokoro TTS is also fast on CPU. Don't require CUDA. |
## Python Version Matrix
| Package | Python 3.10 | Python 3.11 | Python 3.12 | Notes |
|---------|-------------|-------------|-------------|-------|
| kokoro | Yes | Yes | Likely yes | Spec says <3.13. Verify 3.12 support. |
| moviepy 2.x | Yes | Yes | Yes | Pure Python + ffmpeg |
| openai-whisper | Yes | Yes | Uncertain | Depends on torch wheels |
| torch | Yes | Yes | Yes (recent) | 3.12 wheels available since late 2024 |
| anthropic | Yes | Yes | Yes | Pure Python |
| APScheduler 3.x | Yes | Yes | Yes | Pure Python |
| fal-client | Yes | Yes | Yes | Pure Python / httpx |
| Pillow | Yes | Yes | Yes | Binary wheels for all |
| yt-dlp | Yes | Yes | Yes | Pure Python |
## Installation
# Create virtual environment
# Core pipeline
# TTS + Audio
# Scheduling + Web
# Research + YouTube
# AI services (production mode only)
# Dev dependencies
# System dependencies (manual install):
# 1. ffmpeg: https://www.gyan.dev/ffmpeg/builds/ -> add bin/ to PATH
# 2. espeak-ng: https://github.com/espeak-ng/espeak-ng/releases -> Windows installer
#    Then set: PHONEMIZER_ESPEAK_LIBRARY=C:\Program Files\eSpeak NG\libespeak-ng.dll
## Environment Variables
# .env file
## Dependency Management Strategy
## Sources
- Training data (May 2025 cutoff) -- all version numbers are APPROXIMATE
- MoviePy 2.0 release: known from training data, breaking API changes confirmed
- Kokoro TTS: known from training data, espeak-ng dependency confirmed
- APScheduler 3.x vs 4.x: known architectural difference from training data
<!-- GSD:stack-end -->

<!-- GSD:conventions-start source:CONVENTIONS.md -->
## Conventions

Conventions not yet established. Will populate as patterns emerge during development.
<!-- GSD:conventions-end -->

<!-- GSD:architecture-start source:ARCHITECTURE.md -->
## Architecture

Architecture not yet mapped. Follow existing patterns found in the codebase.
<!-- GSD:architecture-end -->

## Planning Artifacts

Phases 1-8 of this project were tracked in `.planning/` (ROADMAP, phase
PLAN/SUMMARY/VERIFICATION docs, backlog entries under `phases/999.x-*`).
Those files are durable plain markdown — read them as project documentation,
don't treat them as a workflow system. Phase 9 (VRAM orchestration) and any
future work do not require any specific planning harness; work on whatever
the user asks for, reading relevant `.planning/` docs when they add context.

## Research Notes (External Vault)

Research, architecture decisions, and the improvement roadmap for this project
live in Dillan's Obsidian vault, outside this directory:

`D:\Dillan Stuff\10 Projects\YouTube Agent\Research\`

Start with `_Index.md` for the doc map and master "what's right / wrong /
improve" table, then `Architecture Verdict.md` and `Improvement Roadmap.md`.
Topic docs cover: Harnesses, Orchestration Frameworks, Local LLM Serving,
Tool Use Patterns, Memory, Evaluation & Observability, Video Pipeline.

When Dillan asks for changes that map to a roadmap item ("do the llama-server
migration", "add WhisperX", "wire Phoenix"), read the relevant topic doc
first — it explains *why* the change is being made and what the success
criteria are. Each topic doc ends with a ranked "what to improve" list; the
roadmap sequences those across weeks/months.

Implement one phase at a time and stop for review (per Dillan's global
CLAUDE.md). Don't try to execute the whole roadmap in one session.
