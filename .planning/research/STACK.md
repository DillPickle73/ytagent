# Technology Stack

**Project:** YTAgent -- Autonomous YouTube Channel Manager
**Researched:** 2026-03-23
**Verification note:** WebSearch, WebFetch, and Bash were unavailable during research. Versions are based on training data (cutoff May 2025). All versions marked LOW confidence should be verified with `pip index versions <package>` before pinning in requirements.txt.

## Recommended Stack

### Python Runtime

| Technology | Version | Purpose | Why | Confidence |
|------------|---------|---------|-----|------------|
| Python | 3.11.x | Runtime | Best balance: Kokoro requires <3.13, and 3.11 has the widest compatibility with ML libs (torch, whisper). 3.12 works but some native deps lag. 3.11 is the safe choice. | HIGH |

**Why not 3.12:** Some native extensions (espeak-ng bindings, torch builds) had delayed 3.12 wheels. 3.11 is battle-tested for ML workloads.
**Why not 3.10:** Misses performance improvements and newer typing features used by recent library versions.

### Core Framework / Orchestration

| Technology | Version | Purpose | Why | Confidence |
|------------|---------|---------|-----|------------|
| anthropic | >=0.39.0 | Claude API SDK | Official SDK. Direct API calls per-agent as spec requires. Supports streaming, tool use, vision. | LOW (verify current) |
| APScheduler | 3.10.x | Job scheduling | Mature, SQLite job store built-in, cron-like triggers. v4 exists but is a rewrite with breaking changes -- stick with 3.x for stability. | MEDIUM |
| Flask | >=3.0 | Approval UI | Lightweight, perfect for local-only approval dashboard. No need for Django's ORM/admin overhead. | HIGH |

**APScheduler 3.x vs 4.x decision:** APScheduler 4.x was a ground-up async rewrite. For a synchronous agent pipeline with SQLite, 3.10.x is simpler, better documented, and has the SQLiteJobStore built in. Use 3.x.

### Video Production

| Technology | Version | Purpose | Why | Confidence |
|------------|---------|---------|-----|------------|
| MoviePy | >=2.0 | Video assembly | v2.0 was a major rewrite (released late 2024). New API: cleaner, faster, better memory management. The project spec's $0 fallback mode depends entirely on this. | MEDIUM |
| ffmpeg | 7.x (system) | Video encoding backend | MoviePy delegates all encoding to ffmpeg. Must be on PATH. Use static Windows build from gyan.dev. | HIGH |
| Pillow | >=10.0 | Image processing | Thumbnail post-processing, text overlays, caption rendering. Rock-solid, no issues on Windows. | HIGH |

**MoviePy 2.x breaking changes:** The v2.0 rewrite changed the import structure significantly. `from moviepy.editor import *` is GONE. Use `from moviepy import VideoFileClip, TextClip, CompositeVideoClip` etc. Many tutorials online reference 1.x API -- ignore them. Key changes:
- `TextClip` now requires ImageMagick OR uses Pillow backend (prefer Pillow on Windows to avoid ImageMagick dependency)
- `CompositeVideoClip` API is similar but constructor args changed
- Duration/fps handling is more explicit
- Memory management improved (context managers)

**ffmpeg Windows install:** Download static build from https://www.gyan.dev/ffmpeg/builds/ (ffmpeg-release-essentials.zip). Extract, add `bin/` to PATH. Do NOT use chocolatey/scoop builds -- they can lag behind.

### Audio / TTS

| Technology | Version | Purpose | Why | Confidence |
|------------|---------|---------|-----|------------|
| kokoro | >=0.3.0 | TTS voice generation | Zero-cost local TTS. High quality voices. Requires espeak-ng as phonemizer backend. Python <3.13 constraint comes from here. | LOW (verify current) |
| espeak-ng | 1.51+ (system) | Phonemizer backend for Kokoro | Required by Kokoro for text-to-phoneme conversion. Windows build available from GitHub releases. | MEDIUM |
| openai-whisper | >=20240930 | Speech-to-text for captions | Generates word-level timestamps for subtitle overlay. Use "base" or "small" model for Shorts (short audio = fast). | MEDIUM |

**Kokoro Windows setup:**
1. Install espeak-ng from https://github.com/espeak-ng/espeak-ng/releases (Windows installer)
2. Ensure `espeak-ng.exe` is on PATH or set `PHONEMIZER_ESPEAK_LIBRARY` env var to the DLL path
3. `pip install kokoro` -- will pull in torch, phonemizer, and model weights
4. First run downloads voice models (~500MB-1GB)

**Kokoro gotcha -- espeak-ng DLL path on Windows:** The phonemizer library often can't find espeak-ng on Windows. Set environment variable:
```
PHONEMIZER_ESPEAK_LIBRARY=C:\Program Files\eSpeak NG\libespeak-ng.dll
```

**Whisper model selection for Shorts:**
- `tiny` -- fastest, lowest quality. Fine for generating timestamps, not great for accuracy.
- `base` -- good balance for <=60s audio. ~1GB VRAM. Recommended.
- `small` -- better accuracy, ~2GB VRAM. Use if base produces bad captions.
- Do NOT use `medium` or `large` for Shorts -- overkill and slow.

**Whisper alternative -- faster-whisper:** Consider `faster-whisper` (CTranslate2 backend) instead of `openai-whisper`. 4x faster, lower memory, same accuracy. Uses ONNX-optimized models. Drop-in replacement for caption generation. However, verify Windows CTranslate2 wheel availability.

### AI Video Generation (Production Mode)

| Technology | Version | Purpose | Why | Confidence |
|------------|---------|---------|-----|------------|
| fal-client | >=0.4.0 | fal.ai API client | Async Python client for Kling video generation. Pay-per-use, no subscription. | LOW (verify current) |

**fal.ai Kling usage:** fal.ai provides hosted Kling 1.5/2.0 models. Generate 5-second video clips from text/image prompts. For Shorts: generate 3-4 clips per video, stitch with MoviePy. Cost ~$0.30-0.50 per clip.

**MoviePy fallback mode (critical):** When `USE_AI_VIDEO=False`, the production agent must assemble videos using:
- Stock-style visuals from Pillow-generated graphics
- Text animations / kinetic typography
- Ken Burns effect on static images
- Caption overlays from Whisper timestamps
This is the $0 dev/test path and must be fully functional before any fal.ai integration.

### Image Generation (Thumbnails)

| Technology | Version | Purpose | Why | Confidence |
|------------|---------|---------|-----|------------|
| huggingface-hub | >=0.20.0 | HuggingFace Inference API client | Free tier API for FLUX.1-schnell image generation. No local GPU needed. | MEDIUM |
| Pillow | >=10.0 | Thumbnail post-processing | Text overlay, branding, resize to YouTube thumbnail specs (1280x720). | HIGH |

**FLUX.1-schnell via HuggingFace:** Use the free Inference API, not local inference. The model is ~12GB and requires significant VRAM locally. The free API tier has rate limits but is sufficient for 3-4 thumbnails/week.

```python
from huggingface_hub import InferenceClient
client = InferenceClient()
image = client.text_to_image("documentary thumbnail, dramatic lighting, ...")
```

### Research / Data

| Technology | Version | Purpose | Why | Confidence |
|------------|---------|---------|-----|------------|
| yt-dlp | >=2024.0 | YouTube scraping | Competitor channel analysis, trending topic research. Actively maintained fork of youtube-dl. Updates frequently to track YouTube changes. | MEDIUM |
| pytrends | >=4.9.0 | Google Trends API | Trending topic discovery. Unofficial API -- can break. Needs fallback chain. | MEDIUM |
| google-api-python-client | >=2.100.0 | YouTube Data API v3 | Upload, metadata, analytics. Official Google SDK. | MEDIUM |
| google-auth-oauthlib | >=1.0.0 | OAuth2 for YouTube API | Required for YouTube upload authentication. | HIGH |

**yt-dlp Windows note:** Works natively on Windows. Install via pip. Requires ffmpeg on PATH for post-processing.

**pytrends reliability warning:** pytrends uses an unofficial Google Trends endpoint. Google periodically changes the API, breaking pytrends. Always implement a fallback chain:
1. pytrends (primary)
2. yt-dlp competitor scraping (fallback)
3. Hardcoded topic seed list (last resort)

### Database / State

| Technology | Version | Purpose | Why | Confidence |
|------------|---------|---------|-----|------------|
| sqlite3 | (stdlib) | Pipeline state machine | Built into Python. No server. Perfect for single-machine agent orchestration. Use WAL mode for concurrent reads. | HIGH |

**SQLite schema approach:** Use a migration-based approach from day one. Even though it's "just SQLite," schema will evolve as agents are added. Simple approach: numbered SQL files in `migrations/` applied on startup.

**WAL mode is essential:** Without WAL, SQLite locks the entire database on writes. With APScheduler + multiple agents, you need concurrent read access.

```python
conn.execute("PRAGMA journal_mode=WAL")
conn.execute("PRAGMA busy_timeout=5000")
```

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

Critical compatibility check for the full stack on Python 3.11:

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

**Recommendation: Pin Python 3.11.x** -- maximum compatibility, zero risk.

## Installation

```bash
# Create virtual environment
python -m venv .venv
source .venv/Scripts/activate  # Windows Git Bash

# Core pipeline
pip install anthropic moviepy Pillow pydantic python-dotenv PyYAML

# TTS + Audio
pip install kokoro openai-whisper

# Scheduling + Web
pip install "APScheduler>=3.10,<4.0" Flask

# Research + YouTube
pip install yt-dlp pytrends google-api-python-client google-auth-oauthlib

# AI services (production mode only)
pip install fal-client huggingface-hub

# Dev dependencies
pip install pytest rich loguru

# System dependencies (manual install):
# 1. ffmpeg: https://www.gyan.dev/ffmpeg/builds/ -> add bin/ to PATH
# 2. espeak-ng: https://github.com/espeak-ng/espeak-ng/releases -> Windows installer
#    Then set: PHONEMIZER_ESPEAK_LIBRARY=C:\Program Files\eSpeak NG\libespeak-ng.dll
```

## Environment Variables

```bash
# .env file
ANTHROPIC_API_KEY=           # Claude API (empty for mock mode)
YOUTUBE_CLIENT_SECRET=       # OAuth2 JSON path (empty until YouTube integration)
FAL_KEY=                     # fal.ai API key (empty for MoviePy fallback mode)
HF_TOKEN=                    # HuggingFace token (optional, free tier works without)
USE_AI_VIDEO=False           # Toggle fal.ai Kling vs MoviePy fallback
PHONEMIZER_ESPEAK_LIBRARY=C:\Program Files\eSpeak NG\libespeak-ng.dll
```

## Dependency Management Strategy

Use `requirements.txt` with pinned versions (not ranges) for reproducibility. Generate with `pip freeze` after confirming everything works. Keep a `requirements-dev.txt` for test/dev tools.

Do NOT use Poetry or Pipenv -- they add complexity for a single-developer project. Plain venv + requirements.txt is sufficient.

## Sources

- Training data (May 2025 cutoff) -- all version numbers are APPROXIMATE
- MoviePy 2.0 release: known from training data, breaking API changes confirmed
- Kokoro TTS: known from training data, espeak-ng dependency confirmed
- APScheduler 3.x vs 4.x: known architectural difference from training data

**IMPORTANT: All version numbers should be verified with `pip index versions <package>` before pinning. This research was conducted without web access.**
