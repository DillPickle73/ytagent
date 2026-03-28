---
phase: 04-audio-video-production
plan: 01
subsystem: production-agent
tags: [tts, whisper, pillow, flux, visual-templates, audio-pipeline]
dependency_graph:
  requires:
    - ytagent/agents/base.py
    - ytagent/agents/fixtures/script_fixture.json
    - ytagent/config/models.py
    - ytagent/tools/filesystem.py
    - ytagent/db/schema.py
  provides:
    - ProductionAgent (TTS, Whisper captions, visual template generation)
    - ProductionConfig (voice, speed, caption, hf_token settings)
    - visual_log DB table (VIDP-06 template tracking)
    - ytagent/assets/intro_sfx.wav (brand SFX placeholder)
    - ytagent/agents/fixtures/production_audio.wav (mock TTS fixture)
    - ytagent/agents/fixtures/production_fixture.json (mock production metadata)
  affects:
    - ytagent/db/schema.py (visual_log table added)
    - ytagent/tools/filesystem.py (audio subdir added)
    - ytagent/config/models.py (ProductionConfig + AppConfig.production)
    - requirements.txt (moviepy pinned to >=2.2.1)
tech_stack:
  added:
    - soundfile (audio I/O for TTS output validation)
    - kokoro (lazy import, Kokoro TTS)
    - openai-whisper (lazy import, word-level captions)
    - huggingface-hub (lazy import, FLUX.1 image generation)
    - Pillow (already present, Pillow fallback visuals)
  patterns:
    - Lazy imports for optional heavy deps (kokoro, whisper, soundfile, huggingface_hub)
    - espeak-ng DLL detection via PHONEMIZER_ESPEAK_LIBRARY env var
    - Mock fallback: fixture WAV + placeholder word list when deps absent
    - VIDP-06: template rotation via visual_log DB query + index rotation
key_files:
  created:
    - ytagent/agents/production.py
    - ytagent/agents/fixtures/production_fixture.json
    - ytagent/agents/fixtures/production_audio.wav
    - ytagent/assets/intro_sfx.wav
  modified:
    - requirements.txt (moviepy>=2.0 -> moviepy>=2.2.1)
    - ytagent/config/models.py (ProductionConfig + AppConfig.production field)
    - ytagent/tools/filesystem.py (added "audio" to CHANNEL_SUBDIRS)
    - ytagent/db/schema.py (CREATE_VISUAL_LOG + init_db list)
decisions:
  - "Lazy imports for all external deps (kokoro, whisper, soundfile, huggingface_hub) — avoids ImportError when optional libs not installed; consistent with dev $0 mode"
  - "espeak-ng detection checks PHONEMIZER_ESPEAK_LIBRARY env var AND file existence — robustly handles partial installs"
  - "make_scene_visual() does NOT call _log_template_type() — logging happens once per video in Plan 02 produce(), not once per scene"
  - "Plan verification script passes video_id=1 which violates FK constraint on empty DB — actual usage correct (video_id from existing videos row or None for nullable)"
metrics:
  duration_minutes: 4
  completed_date: "2026-03-28"
  tasks_completed: 2
  files_created: 4
  files_modified: 4
---

# Phase 04 Plan 01: Audio Pipeline and Visual Template System Summary

Kokoro TTS audio generation with espeak-ng detection fallback, Whisper word-level captioning, and 4-type Pillow visual template system with VIDP-06 rotation enforcement.

## Tasks Completed

| Task | Name | Commit | Files |
|------|------|--------|-------|
| 1 | Config, deps, schema, filesystem, and asset scaffolding | 5a39ff8 | requirements.txt, models.py, filesystem.py, schema.py, intro_sfx.wav, production_audio.wav, production_fixture.json |
| 2 | ProductionAgent — audio pipeline and visual template system | a2f9162 | ytagent/agents/production.py |

## What Was Built

**ProductionAgent** (`ytagent/agents/production.py`) — 471-line class extending BaseAgent with:

- `generate_audio(narration_text, output_path)`: Kokoro TTS with espeak-ng DLL detection. Falls back to silent 1s fixture WAV when mock mode or espeak-ng absent. Real path: KPipeline with `am_michael` voice at 1.1x speed, soundfile output, AUDO-03 duration validation (40-70s range).

- `generate_captions(wav_path)`: Whisper word-level transcription with lazy model load singleton. Mock returns 5 placeholder word dicts. Real path: `whisper.load_model("base")` + `transcribe(..., word_timestamps=True)`.

- `_classify_template(b_roll_text, last_template)`: Keyword-matching B-roll text into 4 template types. VIDP-06 rotation: if matched type equals last_template, advances to next in rotation list `["gradient_text", "ken_burns", "data_viz", "abstract"]`.

- `_generate_pillow_fallback(text, output_path, template_type)`: 1080x1920 PNG images for each of 4 templates. gradient_text=dark blue→purple gradient with centered text. ken_burns=teal gradient with ellipse shapes. data_viz=dark bg with mock horizontal bar chart. abstract=dark gradient with geometric polygon/ellipse outlines.

- `_generate_flux_still(prompt, output_path)`: HuggingFace InferenceClient FLUX.1-schnell call. Returns None if HF_TOKEN absent or on any exception (graceful degradation).

- `make_scene_visual(b_roll_text, duration, scene_index, video_id, output_dir)`: Orchestrates template selection, tries FLUX.1 for ken_burns, falls back to Pillow for all others.

- `_log_template_type(video_id, template_type)` / `_get_last_template_type(channel_id)`: visual_log DB helpers for VIDP-06 tracking.

**Supporting scaffolding:**
- `ProductionConfig` Pydantic model in models.py (voice, speed, sfx_path, caption_font, caption_y_position, hf_token_env)
- `visual_log` SQLite table (channel_id, video_id, template_type, ts)
- `"audio"` added to `CHANNEL_SUBDIRS` in filesystem.py
- Silent placeholder WAV files (intro_sfx.wav=0.5s, production_audio.wav=1.0s)
- `moviepy>=2.2.1` pinned (Pillow 12 fix per research)

## Deviations from Plan

### Auto-fixed Issues

None — plan executed exactly as written.

### Plan Notes

**[Rule 1 - Test script] Plan verification test uses video_id=1 on empty DB**
- **Found during:** Task 2 verification
- **Issue:** Plan's `<verify>` script calls `agent._log_template_type(1, 'gradient_text')` but the in-memory DB has no videos table row with id=1, causing FK constraint failure
- **Fix:** Ran verification with `video_id=None` (nullable per schema) and confirmed correct behavior. Implementation is correct — in real usage video_id comes from an existing videos row. The plan test is a minor oversight.
- **Impact:** None — code is correct; FK enforcement is working as designed

## Known Stubs

None — all methods are fully implemented. Mock mode uses fixture data, not stubs that would surface in UI.

## Self-Check: PASSED

All created files exist on disk. Both task commits (5a39ff8, a2f9162) verified in git log.
