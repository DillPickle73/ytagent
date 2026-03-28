---
phase: 4
slug: audio-video-production
status: draft
nyquist_compliant: false
wave_0_complete: false
created: 2026-03-27
---

# Phase 4 — Validation Strategy

> Per-phase validation contract for feedback sampling during execution.

---

## Test Infrastructure

| Property | Value |
|----------|-------|
| **Framework** | pytest 9.0.2 |
| **Config file** | `pytest.ini` (testpaths=tests, pythonpath=.) |
| **Quick run command** | `python -m pytest tests/agents/test_production.py -x -q` |
| **Full suite command** | `python -m pytest tests/ -q` |
| **Estimated runtime** | ~15 seconds (mock-heavy, no real TTS/Whisper/MoviePy in unit tests) |

---

## Sampling Rate

- **After every task commit:** Run `python -m pytest tests/agents/test_production.py -x -q`
- **After every plan wave:** Run `python -m pytest tests/ -q`
- **Before `/gsd:verify-work`:** Full suite must be green
- **Max feedback latency:** 15 seconds

---

## Per-Task Verification Map

| Task ID | Plan | Wave | Requirement | Test Type | Automated Command | File Exists | Status |
|---------|------|------|-------------|-----------|-------------------|-------------|--------|
| 04-01-01 | 01 | 1 | AUDO-01 | unit (mock) | `pytest tests/agents/test_production.py::test_tts_generates_wav -x` | No — Wave 0 | ⬜ pending |
| 04-01-02 | 01 | 1 | AUDO-02 | unit (mock) | `pytest tests/agents/test_production.py::test_whisper_word_timings -x` | No — Wave 0 | ⬜ pending |
| 04-01-03 | 01 | 1 | AUDO-03 | unit | `pytest tests/agents/test_production.py::test_audio_validation -x` | No — Wave 0 | ⬜ pending |
| 04-02-01 | 02 | 1 | VIDP-01 | unit (fixture) | `pytest tests/agents/test_production.py::test_video_dimensions -x` | No — Wave 0 | ⬜ pending |
| 04-02-02 | 02 | 1 | VIDP-02 | unit | `pytest tests/agents/test_production.py::test_caption_clips -x` | No — Wave 0 | ⬜ pending |
| 04-02-03 | 02 | 1 | VIDP-03 | unit | `pytest tests/agents/test_production.py::test_intro_sfx_and_cta -x` | No — Wave 0 | ⬜ pending |
| 04-02-04 | 02 | 1 | VIDP-04 | unit | `pytest tests/agents/test_production.py::test_visual_templates -x` | No — Wave 0 | ⬜ pending |
| 04-02-05 | 02 | 1 | VIDP-05 | unit (mock) | `pytest tests/agents/test_production.py::test_flux_fallback -x` | No — Wave 0 | ⬜ pending |
| 04-02-06 | 02 | 1 | VIDP-06 | unit | `pytest tests/agents/test_production.py::test_template_variety -x` | No — Wave 0 | ⬜ pending |
| 04-02-07 | 02 | 1 | VIDP-07 | unit | `pytest tests/agents/test_production.py::test_video_validation -x` | No — Wave 0 | ⬜ pending |
| 04-02-08 | 02 | 1 | VIDP-08 | unit | `pytest tests/agents/test_production.py::test_output_path -x` | No — Wave 0 | ⬜ pending |

*Status: ⬜ pending · ✅ green · ❌ red · ⚠️ flaky*

---

## Wave 0 Requirements

- [ ] `tests/agents/test_production.py` — stubs for all AUDO-* and VIDP-* requirements (new file)
- [ ] `ytagent/agents/fixtures/production_audio.wav` — 1-second silent WAV for mock TTS
- [ ] `ytagent/agents/fixtures/production_fixture.json` — mock produce() return value
- [ ] `ytagent/assets/intro_sfx.wav` — default brand SFX (royalty-free placeholder)
- [ ] `ytagent/assets/` directory creation
- [ ] pip installs: `moviepy>=2.2.1 kokoro>=0.9.4 "misaki[en]" soundfile "openai-whisper>=20240930"`
- [ ] `requirements.txt` update: `moviepy>=2.0` → `moviepy>=2.2.1`
- [ ] Pre-download Whisper base model: `python -c "import whisper; whisper.load_model('base')"`
- [ ] Verify `image_transform()` / frame-transform API name in MoviePy 2.2.1
- [ ] Add `template_type TEXT` column to `videos` table (or create `visual_log` table)
- [ ] Add `audio/` to `CHANNEL_SUBDIRS` in `filesystem.py`

---

## Manual-Only Verifications

| Behavior | Requirement | Why Manual | Test Instructions |
|----------|-------------|------------|-------------------|
| Kokoro voice sounds deep/authoritative | D-01 | Subjective audio quality | Play generated WAV, assess voice quality |
| Caption readability on varied backgrounds | D-05 | Visual inspection needed | Review rendered video captions at mobile size |
| Ken Burns zoom-pan visual quality | VIDP-04 | Visual output assessment | Watch rendered video, check smooth animation |
| CTA overlay readable in final 3s | D-14 | Visual inspection | Watch last 3s of rendered video |

---

## Validation Sign-Off

- [ ] All tasks have `<automated>` verify or Wave 0 dependencies
- [ ] Sampling continuity: no 3 consecutive tasks without automated verify
- [ ] Wave 0 covers all MISSING references
- [ ] No watch-mode flags
- [ ] Feedback latency < 15s
- [ ] `nyquist_compliant: true` set in frontmatter

**Approval:** pending
