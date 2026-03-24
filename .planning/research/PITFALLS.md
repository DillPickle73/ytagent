# Domain Pitfalls

**Domain:** Autonomous YouTube faceless channel management (AI-generated documentary Shorts)
**Researched:** 2026-03-23
**Overall confidence:** MEDIUM (training data only -- no live web verification available)

---

## Critical Pitfalls

Mistakes that cause channel termination, full rewrites, or project abandonment.

---

### Pitfall 1: YouTube "Inauthentic Content" Termination

**What goes wrong:** YouTube's January 2026 sweep removed 16 channels with 35M combined subscribers. Channels flagged as "reused content" or "repetitive AI-generated content" are terminated without appeal. This is the single biggest existential risk.

**Why it happens:**
- Identical narrative structures across videos (same hook style, same pacing, same transitions)
- TTS voice with zero variation in tone, speed, or inflection
- Stock footage or AI imagery repeated across videos with only text overlay changes
- No editorial voice -- content reads like a Wikipedia summary, not a human perspective
- Missing or incorrect AI disclosure labels
- Upload cadence that signals automation (exactly every N hours, always same time)

**Consequences:** Permanent channel termination, loss of all subscriber/watch-hour progress, potential account-level ban affecting all channels on the Google account.

**Warning signs:**
- YouTube Studio showing "Limited or no ads" on multiple videos simultaneously
- Community Guidelines strikes appearing for "spam/deceptive practices"
- Sudden drop in impressions (shadow-suppression before formal action)
- Receiving "reused content" or "repetitive content" flags in monetization review

**Prevention:**
1. **Structural diversity enforcement is non-negotiable.** Maintain a registry of hook styles, narrative arcs, visual approaches, and transition patterns. Never repeat the same combination within 10 videos. The spec already mentions this -- implement it as a hard constraint, not a soft preference.
2. **Editorial voice injection.** Every script must contain opinion, judgment, or perspective that a summarization bot would not produce. "Here is what happened" is AI slop. "This is why it matters and why most people miss the real story" is editorial.
3. **TTS variation.** Vary speaking rate (150-170 WPM range), add strategic pauses, and if Kokoro supports it, adjust pitch/emotion parameters per video.
4. **Upload cadence jitter.** Never upload at exactly the same time. Add random offsets of 1-6 hours. Vary days per week (3 one week, 4 the next, 2 occasionally).
5. **Mandatory AI disclosure.** Set the `madeForKids=false` and use YouTube's "Altered or synthetic content" label on every upload. Omitting this is grounds for immediate termination.
6. **Human approval gate must remain.** Never bypass it, even after confidence grows. One bad video can trigger a review of the entire channel.

**Phase relevance:** Every phase, but especially Phase 2 (script generation) and Phase 3 (video production). The diversity enforcement system should be built into Phase 2 as a core feature, not bolted on later.

**Confidence:** HIGH -- YouTube's enforcement pattern is well-documented and the January 2026 sweep is confirmed in the spec.

---

### Pitfall 2: MoviePy v1 vs v2 API Breakage

**What goes wrong:** MoviePy v2 (released 2024) completely rewrote the API. `VideoFileClip`, `TextClip`, `CompositeVideoClip`, and audio handling all changed signatures. Code written for v1 tutorials/examples fails silently or throws cryptic errors on v2. Most online tutorials and Stack Overflow answers still reference v1.

**Why it happens:**
- `pip install moviepy` installs v2 by default
- v2 changed `TextClip` constructor (no more `txt` parameter, uses `text` instead)
- v2 removed `moviepy.editor` -- all imports are now `from moviepy import *`
- Audio composition changed from `CompositeAudioClip` approach
- `ImageClip` duration handling differs
- `.resize()` renamed / signature changed

**Consequences:** Weeks of debugging cryptic errors. Working code from tutorials breaks. Video assembly pipeline is the core of the product.

**Warning signs:**
- `ImportError: cannot import name 'editor' from 'moviepy'` (using v2 with v1 code)
- `TypeError` on `TextClip` or `ImageClip` constructors
- Videos rendering with no audio or wrong timing

**Prevention:**
1. **Pin MoviePy version explicitly.** Either `moviepy>=2.0,<3.0` (and write for v2 API) or `moviepy==1.0.3` (last stable v1). Recommendation: use v2 since it is the maintained version, but verify every API call against v2 docs.
2. **Build a thin wrapper layer** (`tools/video_editor.py`) that abstracts MoviePy calls. If the API changes again, only one file needs updating.
3. **Integration test the video pipeline early** (Phase 3). Do not wait until the full pipeline is connected. Have a standalone test that generates a 10-second video with text overlay, audio track, and captions.
4. **Do not copy code from tutorials without checking the MoviePy version.** Most tutorials are v1.

**Phase relevance:** Phase 3 (video production). This should be validated in the first task of that phase.

**Confidence:** MEDIUM -- API differences are real; exact v2 API details should be verified against current docs.

---

### Pitfall 3: Kokoro TTS + espeak-ng Windows Installation Failure

**What goes wrong:** Kokoro TTS depends on `espeak-ng` as a system-level dependency for phonemization. On Windows, espeak-ng installation is non-trivial: the official installer may not add itself to PATH, DLL loading fails if architecture mismatches (x86 vs x64), and Python bindings (`phonemizer` or `piper-phonemize`) may not find the library. Additionally, Kokoro requires Python 3.10-3.12 specifically.

**Why it happens:**
- espeak-ng Windows builds are community-maintained, not official releases
- PATH configuration requires manual intervention
- DLL search order on Windows differs from Linux
- Python `phonemizer` package expects espeak-ng in specific locations
- Kokoro's `pip install` does not install espeak-ng automatically

**Consequences:** TTS pipeline completely broken on Windows. Since TTS is the voiceover engine, no TTS = no videos.

**Warning signs:**
- `FileNotFoundError` or `OSError` mentioning espeak
- `phonemizer` raising "espeak not found" errors
- Kokoro loading but producing silence or garbage audio
- Works on one machine, fails on another (PATH differences)

**Prevention:**
1. **Document exact installation steps for Windows** in a setup script or README. Include: download URL, installer options, PATH configuration, verification command (`espeak-ng --version`).
2. **Build a TTS health check** that runs at startup and gives a clear error message if espeak-ng is missing or misconfigured.
3. **Pin Python version in project config** (`pyproject.toml` requires-python = ">=3.10,<3.13"`).
4. **Have a fallback TTS option.** If Kokoro fails, fall back to `pyttsx3` (which uses Windows SAPI voices). Quality is worse but it unblocks development.
5. **Test TTS in isolation before integrating** into the video pipeline.

**Phase relevance:** Phase 1 (environment setup). This must be validated before any other work begins.

**Confidence:** MEDIUM -- espeak-ng Windows issues are well-known in the TTS community; exact Kokoro behavior should be verified.

---

### Pitfall 4: YouTube API Quota Exhaustion

**What goes wrong:** YouTube Data API v3 has a 10,000 unit daily quota. Video uploads cost 1,600 units each. But developers forget that `list` operations, metadata updates, thumbnail uploads, and search queries also consume quota. A naive implementation that polls for video status, fetches analytics, and retries failed operations can exhaust quota before a single upload.

**Why it happens:**
- `videos.insert` = 1,600 units
- `videos.update` = 50 units
- `thumbnails.set` = 50 units
- `search.list` = 100 units (very expensive for quota)
- `videos.list` = 1 unit (cheap but adds up in polling loops)
- Retry logic without exponential backoff burns quota on transient failures
- Analytics polling in tight loops

**Consequences:** Quota exhaustion means no uploads for the rest of the day. If the system does not track quota, it may fail mid-upload (metadata set but thumbnail missing, or video uploaded but not transitioned to public).

**Warning signs:**
- `quotaExceeded` errors from YouTube API
- Uploads succeeding but thumbnails/metadata failing
- Videos stuck in "private" because the privacy update call was quota-blocked

**Prevention:**
1. **Build quota_tracker.py as a hard gate, not a soft counter.** Every API call must check remaining quota before executing. Reject operations that would exceed the budget.
2. **Budget allocation per operation.** Reserve 1,600 + 50 + 50 = 1,700 units per upload cycle. With 10K daily quota, that is 5 full upload cycles max (leaving 1,500 for monitoring/analytics).
3. **Never use `search.list` for competitor analysis.** Use `yt-dlp` (scraping, no API quota) for competitor video discovery. Reserve API quota for uploads and channel management only.
4. **Batch operations where possible.** `videos.list` accepts up to 50 video IDs in one call (still 1 unit).
5. **Upload as a single atomic operation.** Upload video, set thumbnail, update metadata, and transition privacy in one sequence. If any step fails, do not retry until next quota window.
6. **Cache API responses aggressively.** Channel stats, video lists -- cache with TTL of 1+ hours.

**Phase relevance:** Phase 4 (YouTube integration). The quota tracker must be built before any API calls are made.

**Confidence:** HIGH -- YouTube API quota costs are well-documented and stable.

---

### Pitfall 5: pytrends Google Blocking / Rate Limiting

**What goes wrong:** `pytrends` (unofficial Google Trends API) gets blocked aggressively by Google. Requests return 429 errors, empty responses, or CAPTCHA challenges after just a few calls. Google has no official Trends API, so there is no paid tier to upgrade to.

**Why it happens:**
- pytrends scrapes Google Trends HTML/AJAX endpoints
- Google rate-limits and blocks automated access
- No authentication mechanism -- all requests look like scraping
- IP-based blocking means the entire machine loses access
- Behavior changes without notice (Google updates endpoints)

**Consequences:** Topic research pipeline breaks silently. System either crashes or produces stale/empty trend data, leading to content about non-trending topics.

**Warning signs:**
- `pytrends.exceptions.TooManyRequestsError`
- Empty DataFrames returned from `interest_over_time()`
- Trends data that hasn't changed in days (stale cache being served)

**Prevention:**
1. **pytrends must never be the primary research source.** Use it as one signal in a fallback chain: yt-dlp competitor scraping (primary) -> pytrends (secondary) -> curated topic seeds (tertiary).
2. **Rate limit aggressively.** Maximum 1 pytrends request per 60 seconds. Batch keywords (up to 5 per request).
3. **Cache trend data for 24-48 hours.** Trends do not change minute-to-minute.
4. **Implement circuit breaker pattern.** After 3 consecutive failures, disable pytrends for 24 hours and rely on fallbacks.
5. **Consider replacing pytrends entirely** with YouTube's own trending signals via yt-dlp (trending tab scraping, competitor video recency analysis).

**Phase relevance:** Phase 2 (research agent). Build the fallback chain from day one -- never rely solely on pytrends.

**Confidence:** HIGH -- pytrends blocking is one of the most commonly reported issues in the Python ecosystem.

---

## Moderate Pitfalls

---

### Pitfall 6: Whisper Model Loading Bloats Memory and Startup Time

**What goes wrong:** OpenAI Whisper requires PyTorch (~2GB download, ~1-2GB RAM for the library alone). The `base` model adds ~150MB, `small` adds ~500MB, `medium` adds ~1.5GB. Loading the model on every video processing run adds 15-30 seconds of startup time. On a machine without GPU, transcription of a 60-second video takes 30-90 seconds with `base` model.

**Prevention:**
1. **Use `whisper-base` or `whisper-tiny` for Shorts.** 60-second clips do not need `medium` or `large` models. `base` provides adequate accuracy for caption generation.
2. **Load the model once and keep it in memory** across the orchestrator's lifetime. Do not reload per video.
3. **Consider `faster-whisper`** (CTranslate2 backend) instead of OpenAI's official package. It is 4x faster on CPU, uses less RAM, and produces identical output. Avoids the full PyTorch dependency.
4. **Make Whisper optional.** If captions are not needed for a particular video, skip transcription entirely.

**Phase relevance:** Phase 3 (video production). Evaluate `faster-whisper` vs `openai-whisper` at the start of this phase.

**Confidence:** MEDIUM -- performance characteristics are from training data; `faster-whisper` compatibility on Windows should be verified.

---

### Pitfall 7: fal.ai API Pricing Changes and Vendor Lock-in

**What goes wrong:** fal.ai pricing for Kling video generation can change without notice. The project estimates ~$1.74/video, but API pricing for generative AI services is volatile. Services also have rate limits, cold start delays, and may deprecate models.

**Prevention:**
1. **The MoviePy-only fallback mode is the correct architectural decision.** It must always work, always be tested, and always be the default.
2. **Abstract the video generation API** behind an interface. `tools/fal_video.py` should accept a prompt and return a clip path, regardless of whether it used fal.ai, a local model, or stock footage.
3. **Set per-video and per-day cost caps** in config. If fal.ai cost exceeds threshold, fall back to MoviePy mode automatically.
4. **Never hard-code fal.ai-specific parameters** in the video assembly pipeline. The composer should work with any video clip source.

**Phase relevance:** Phase 3 (production mode). The abstraction layer should be designed when MoviePy fallback is built, not when fal.ai is integrated.

**Confidence:** MEDIUM -- vendor pricing volatility is a known pattern; fal.ai specifics from training data.

---

### Pitfall 8: FFmpeg Windows Path and Codec Issues

**What goes wrong:** MoviePy and Whisper both depend on FFmpeg. On Windows, FFmpeg must be on PATH or explicitly configured. Common failures: wrong architecture (x86 vs x64), missing codecs (libx264 not compiled in), PATH not updated after installation, or multiple FFmpeg installations conflicting.

**Prevention:**
1. **Use a single FFmpeg installation** and document the exact download (gyan.dev full build recommended for Windows).
2. **Set `FFMPEG_BINARY` environment variable** explicitly in `.env` rather than relying on PATH.
3. **Validate FFmpeg at startup** with a health check: `ffmpeg -version` and verify `libx264` and `aac` encoders are present.
4. **Pin output format parameters.** Always render with `-c:v libx264 -c:a aac -pix_fmt yuv420p` for maximum YouTube compatibility.

**Phase relevance:** Phase 1 (environment setup). Validate alongside espeak-ng.

**Confidence:** HIGH -- FFmpeg Windows issues are extremely well-documented.

---

### Pitfall 9: SQLite Concurrent Access from Multiple Agents

**What goes wrong:** The orchestrator runs multiple agents (research, script, production, SEO) potentially in parallel via APScheduler. SQLite allows only one writer at a time. If two agents try to update the state machine simultaneously, one gets `sqlite3.OperationalError: database is locked`.

**Prevention:**
1. **Use WAL (Write-Ahead Logging) mode.** `PRAGMA journal_mode=WAL` allows concurrent reads with one writer. Set this at database creation.
2. **Set a busy timeout.** `PRAGMA busy_timeout=5000` makes writers wait up to 5 seconds instead of immediately failing.
3. **Serialize write access** through a single database manager class with a threading lock, rather than giving each agent its own connection.
4. **Keep transactions short.** Read state, release, compute, then write. Do not hold a transaction open during long-running operations (API calls, video rendering).

**Phase relevance:** Phase 2 (state machine). Design the DB access pattern correctly from the start.

**Confidence:** HIGH -- SQLite concurrency constraints are well-established.

---

### Pitfall 10: Caption/Subtitle Sync Drift

**What goes wrong:** Whisper transcription timestamps drift from the actual audio, especially when there are pauses, music beds, or the TTS engine inserts unexpected gaps. Captions appear 0.5-2 seconds early or late, making the video look unprofessional.

**Prevention:**
1. **Generate captions from the TTS engine's own timing data**, not from Whisper. If Kokoro outputs word-level timestamps (or can be made to), use those directly. Only use Whisper as a fallback when TTS timestamps are unavailable.
2. **If using Whisper, transcribe the final mixed audio** (after TTS is combined with any background music), not the isolated TTS track.
3. **Add a visual QA check** in the approval UI that shows caption timing alongside the video playback.
4. **For 60-second Shorts, manual review of caption sync is feasible.** Do not skip it.

**Phase relevance:** Phase 3 (video production + captions). Test caption sync with real TTS output, not placeholder audio.

**Confidence:** MEDIUM -- the general problem is well-known; Kokoro-specific timing capabilities need verification.

---

## Minor Pitfalls

---

### Pitfall 11: YouTube Shorts Metadata Gotchas

**What goes wrong:** YouTube Shorts have specific requirements that differ from regular videos. The `#Shorts` hashtag in title/description was originally required but YouTube now auto-detects based on aspect ratio and duration. However, incorrect metadata can prevent Shorts shelf placement.

**Prevention:**
1. Video must be exactly 9:16 aspect ratio, 1080x1920 pixels.
2. Duration must be strictly under 60 seconds (YouTube's cutoff, not 60.0).
3. Do not add `#Shorts` to the title -- it wastes title character space and YouTube auto-detects format.
4. Include `#Shorts` in the description (first 3 hashtags appear as topic tags).
5. Title must be under 100 characters (shorter is better for mobile display -- aim for under 50).

**Phase relevance:** Phase 2 (SEO agent metadata generation).

**Confidence:** MEDIUM -- Shorts requirements evolve; verify current best practices at implementation time.

---

### Pitfall 12: Anthropic API Rate Limits and Cost Overruns

**What goes wrong:** Claude Opus is expensive (~$15/M input, $75/M output tokens). Using Opus for all agents or sending excessively long prompts (full video transcripts, entire competitor analyses) can make per-video costs balloon from the target ~$1.74 to $5+ per video.

**Prevention:**
1. **Use Opus only for script generation** where quality is critical. Use Sonnet for research, SEO, analytics, and all other agents (as the spec already specifies).
2. **Set max_tokens limits** on all API calls. Scripts need ~500 tokens max. SEO metadata needs ~300 tokens.
3. **Minimize context sent.** Send structured summaries, not raw data. The research agent should summarize competitor data before passing to the script agent.
4. **Track cost per video** in the SQLite database. Alert if any video exceeds 2x the target cost.

**Phase relevance:** Phase 2 (all agent implementations). Set token limits from the first API call.

**Confidence:** HIGH -- Anthropic pricing is well-documented.

---

### Pitfall 13: Thumbnail Generation Quality Gap

**What goes wrong:** FLUX.1-schnell via HuggingFace free API generates images, but free-tier has queue times (30-120 seconds), resolution limits, and the model sometimes produces text that is illegible or misspelled. Thumbnails with bad text are a top reason viewers skip videos.

**Prevention:**
1. **Never rely on the AI model to render text in the image.** Generate a clean background/scene image, then overlay text with Pillow using a controlled font.
2. **Use Pillow post-processing** for all text, branding elements, and layout. The AI generates the visual backdrop only.
3. **Have 2-3 thumbnail templates** in Pillow that guarantee readable text placement regardless of the background image.
4. **Show thumbnail preview in the approval UI** at actual YouTube display size (320x180) to catch readability issues.

**Phase relevance:** Phase 3 (thumbnail generation). Design Pillow templates before integrating FLUX.

**Confidence:** MEDIUM -- AI text generation limitations are well-known; HuggingFace free tier specifics may change.

---

## Phase-Specific Warnings

| Phase | Likely Pitfall | Mitigation |
|-------|---------------|------------|
| Phase 1 (Setup) | espeak-ng + FFmpeg Windows installation (#3, #8) | Health check scripts that validate all system deps at startup |
| Phase 2 (Research + Script) | pytrends blocking (#5), Anthropic cost overruns (#12) | Fallback chain for research; token budgets for all API calls |
| Phase 2 (State Machine) | SQLite concurrency (#9) | WAL mode + serialized writes from day one |
| Phase 3 (Video Production) | MoviePy v2 API breakage (#2), Whisper memory (#6) | Pin versions, build wrapper layer, evaluate faster-whisper |
| Phase 3 (Captions) | Caption sync drift (#10) | Use TTS timestamps over Whisper when available |
| Phase 3 (Thumbnails) | AI text illegibility (#13) | Pillow text overlay, never AI-rendered text |
| Phase 4 (YouTube Upload) | Quota exhaustion (#4), Shorts metadata (#11) | Quota tracker as hard gate, validate format requirements |
| Phase 4 (Publishing) | Channel termination (#1) | Structural diversity, editorial voice, AI disclosure, upload jitter |
| All Phases | fal.ai vendor lock-in (#7) | MoviePy fallback must always work; abstraction layer |

## Cross-Cutting Concerns

### The "Works in Dev, Fails in Production" Gap
The project has a $0 development mode and a paid production mode. The biggest meta-pitfall is building everything in dev mode and discovering issues only when real money and a real YouTube channel are at stake. **Mitigation:** Run the full pipeline end-to-end (including a test YouTube upload to an unlisted video on a throwaway channel) before committing to the production channel.

### The "Automation Looks Like Automation" Problem
Every pitfall in this document traces back to one root cause: automated content looks automated. YouTube's detection is increasingly sophisticated. The system's success depends not on technical execution but on producing content that genuinely adds editorial value. If the scripts read like AI summaries, no amount of structural diversity will save the channel. **The human approval gate is the last line of defense -- it must evaluate "would I watch this?" not just "does this render correctly?"**

---

## Sources

- YouTube Creator Blog and YouTube Help documentation (channel termination policies)
- MoviePy GitHub repository and changelog (v1 to v2 migration)
- Kokoro TTS and espeak-ng GitHub repositories (Windows compatibility)
- YouTube Data API v3 quota documentation
- pytrends GitHub issues (rate limiting reports)
- OpenAI Whisper and faster-whisper documentation
- SQLite documentation (WAL mode, concurrency)
- Project spec (PROJECT.md) for confirmed constraints and January 2026 enforcement data

**Note:** All findings are based on training data (cutoff: early 2025) plus project-provided context about the January 2026 YouTube enforcement action. Live web verification was unavailable during this research session. Findings about YouTube's current enforcement stance and library version specifics should be re-verified during Phase 1 setup.
