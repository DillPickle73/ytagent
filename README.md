# YTAgent

**An autonomous, fully local multi-agent pipeline that researches, writes, produces, and packages documentary-style YouTube Shorts — with a human approval gate before anything goes live.**

## What it is (and why)

YTAgent runs a faceless documentary YouTube channel end-to-end on a single Windows machine: it scrapes competitors and Google Trends for topic ideas, writes a structurally diverse ≤60-second script with a local LLM, narrates it with local TTS, assembles a 9:16 vertical video with karaoke captions, generates SEO metadata and a thumbnail, and queues the result in a local web UI where a human approves or rejects it.

Two design goals drive everything:

1. **$0 to run.** Every stage has a local or free path. The LLM is Gemma 4 served by LM Studio on localhost (OpenAI-compatible API — no cloud key). TTS is Kokoro. Captions are Whisper. Video assembly is MoviePy + Pillow, with optional local AI video clips via LTX-2 (through a [Wan2GP](https://github.com/deepbeepmeep/Wan2GP) subprocess) when a GPU is available. There is also a full mock mode (`YTAGENT_MOCK=1`) that runs the whole pipeline from fixtures with no LLM server at all.
2. **Not AI slop.** YouTube removes channels for "inauthentic content," so the system enforces structural variation (5 hook styles × 3 narrative arcs with combo dedup), validates every stage's output against schemas before advancing, rotates visual templates, caps upload cadence, and never publishes without human approval.

## Features

- **Four-stage pipeline on a SQLite state machine** — every video moves `QUEUED → SCRIPTED → SEO_DONE → PRODUCED → PENDING_APPROVAL` with legal-transition enforcement, per-stage `FAILED_*` states, retry with a structured error taxonomy (transient / validation / fatal), and a `verified_at` stamp only after the stage's artifact passes validation.
- **Research agent** — scrapes 5–15 competitor channels via yt-dlp, pulls Google Trends via pytrends (with fallback chain and network retry via tenacity), scores topics by trend velocity and CPM keywords, and dedups against the last 90 days of produced topics.
- **Script agent** — local LLM structured output (JSON Schema via `response_format`) producing a hook, 3-act arc, per-line B-roll directions, and a CTA in ≤145 narration words; deterministic self-rejection rules re-prompt on rule violations.
- **Production agent** — Kokoro TTS narration, Whisper word-level caption timing, and either Pillow-generated visual templates (gradient text / Ken Burns / data viz / abstract, rotation-enforced, $0) or real LTX-2 video clips per script line at 720×1280.
- **SEO + thumbnail agent** — one LLM call returns two title variants, description, 15 tags, 3 hashtags, and a thumbnail prompt; thumbnail via FLUX.1-schnell (free HuggingFace API) with a Pillow fallback.
- **Sequential VRAM orchestration** — LLM stages run first, then the orchestrator evicts the LM Studio model (`lms unload`) before GPU video generation starts, so a single consumer GPU never OOMs.
- **Human approval gate** — Flask UI at `localhost:5000` with video preview, approve/reject/discard, and 1–10 quality ratings that feed back into future prompts.
- **Eval substrate** — opt-in prompt-regression suite (`pytest -m eval`), an optional cloud judge for rubric scoring (skips cleanly when no API key is set), and a weekly judge-sampling CLI for judge-vs-human correlation.
- **Observability** — optional Arize Phoenix tracing of every LLM call (`YTAGENT_PHOENIX=1`).
- **Multi-channel from day one** — every table, file path, and agent is scoped by `channel_id`.

## Architecture

One video flows through the orchestrator like this (module paths are real):

```
ytagent/agents/research.py        ── fills the topic queue (on demand)
        │
        ▼
ytagent/orchestrator.py           ── advances the state machine, one stage at a time
        │
        ├─ 1. ytagent/stages/script.py         QUEUED → SCRIPTED      (local LLM)
        ├─ 2. ytagent/stages/seo_thumbnail.py  SCRIPTED → SEO_DONE    (local LLM)
        │        ── then ytagent/tools/vram.py evicts the LLM from VRAM ──
        ├─ 3. ytagent/stages/production.py     SEO_DONE → PRODUCED    (TTS + captions + video)
        │         └─ ytagent/stages/wan2gp_client.py  (optional LTX-2 clips, subprocess)
        └─ 4. auto-advance                     PRODUCED → PENDING_APPROVAL
        │
        ▼
ytagent/approval/app.py           ── Flask review UI: approve / reject / discard
```

Supporting layers:

- `ytagent/db/state_machine.py` — pipeline states, legal transitions, error taxonomy
- `ytagent/db/schema.py`, `ytagent/db/helpers.py` — SQLite (WAL) schema + artifact loaders
- `ytagent/db/quota_tracker.py` — YouTube API daily quota enforcement (10,000 units/day)
- `ytagent/validation.py`, `ytagent/schemas.py` — per-stage output validation gates (Pydantic)
- `ytagent/judge.py`, `ytagent/eval_sampling.py` — optional cloud judge + weekly sampling
- `ytagent/telemetry.py` — Phoenix tracing bootstrap
- `ytagent/config/` — Pydantic config models + `config.yaml` loader

A plain-English end-to-end walkthrough with diagrams lives in [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md).

## Demo

<!-- TODO: record a GIF of the pipeline run + approval UI and embed it here -->
> **TODO:** demo GIF coming — a full `python -m ytagent demo` run ending in the Flask approval UI.

## Prerequisites

- **Windows 11** (developed and tested native Windows; no Docker/WSL)
- **Python ≥3.10, <3.13** (Kokoro TTS constraint — 3.11 recommended)
- **ffmpeg** on PATH (static build from [gyan.dev](https://www.gyan.dev/ffmpeg/builds/)) — video encoding
- **espeak-ng** ([Windows installer](https://github.com/espeak-ng/espeak-ng/releases)) — Kokoro's phonemizer backend
- **LM Studio** serving a local model (default: Gemma 4) at `http://localhost:1234/v1` — or skip it entirely with `YTAGENT_MOCK=1`
- *(Optional, for AI video clips)* a CUDA GPU + a local [Wan2GP](https://github.com/deepbeepmeep/Wan2GP) clone in its own environment (it pins `moviepy==1.0.3`, which conflicts with this project's `moviepy>=2.0` — hence the subprocess design)

`python -m ytagent` runs startup checks and tells you exactly which of these it can't find.

## Setup

```bash
# 1. Create and activate a virtual environment
python -m venv .venv
source .venv/Scripts/activate        # Git Bash; use .venv\Scripts\activate on cmd

# 2. Install torch CPU-only first (it's ~2GB and Kokoro/Whisper need it)
pip install torch --index-url https://download.pytorch.org/whl/cpu

# 3. Install everything else
pip install -r requirements.txt

# 4. Configure secrets and paths
cp .env.example .env                 # then fill in what you use (all optional in mock mode)

# 5. Review config.yaml — LLM URL/model, video settings, competitor channels, wan2gp
```

## Running it

```bash
# Startup checks + initialize the database
python -m ytagent

# Run one full pipeline cycle on a test topic (script → SEO → production → approval queue)
python -m ytagent demo

# Fully offline mock run (no LLM server, fixture responses, $0)
YTAGENT_MOCK=1 python -m ytagent demo

# Grade a sample of approved videos with the cloud judge (no-op without API key)
python -m ytagent judge-sample

# Prompt-regression eval suite (needs the local LLM running)
python scripts/run_evals.py

# Regular test suite (no LLM or GPU needed; eval/integration tests auto-skip)
pytest
```

The approval UI serves at `http://127.0.0.1:5000` while the orchestrator runs.

## Project layout

```
ytagent/
├── __main__.py          # CLI entry: startup checks, demo, judge-sample
├── orchestrator.py      # state-machine driver, validation gates, VRAM handoff
├── agents/research.py   # topic discovery (yt-dlp + pytrends + scoring)
├── stages/              # script, seo_thumbnail, production, wan2gp_client
├── approval/            # Flask review UI + desktop notifications
├── db/                  # SQLite schema, state machine, quota tracker
├── config/              # Pydantic config models + loader
├── tools/               # VRAM eviction, filesystem helpers
├── judge.py             # optional cloud judge (rubric scoring)
├── eval_sampling.py     # weekly judge-vs-human sampling
├── telemetry.py         # Phoenix tracing bootstrap
├── validation.py        # per-stage artifact validation
└── schemas.py           # Pydantic artifact schemas
config.yaml              # non-secret settings
.env.example             # secret/path template (copy to .env)
scripts/                 # bench.py, run_evals.py, start_llm.ps1
tests/                   # 270+ tests; eval/integration marked and skipped by default
docs/ARCHITECTURE.md     # end-to-end walkthrough
.planning/               # design history: roadmap, phase plans, verification docs
```

## Status

This is a **learning project**, built solo to go deep on agent orchestration, local LLM inference, and evaluation — not a product. Honest state of things:

- ✅ **Works today:** the full research → script → SEO → production → approval pipeline, locally, at $0 (mock mode or LM Studio + Pillow visuals), plus LTX-2 AI video clips on a local GPU. 249 tests pass without any external service.
- 🚧 **Not built yet:** the actual YouTube upload step (OAuth flow, private→public publishing with AI disclosure labels), APScheduler-driven autonomous cycles, and the analytics feedback loop. Nothing has been published to a real channel yet.
- 📚 **Design history is in the repo:** `.planning/` holds the phase-by-phase roadmap, plans, and verification docs the project was built against.

## License

[MIT](LICENSE) © 2026 Dillan Amirtham
