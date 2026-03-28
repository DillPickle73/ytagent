---
phase: 04-audio-video-production
plan: 02
subsystem: production-agent
tags: [moviepy, video-assembly, captions, sfx, cta, produce]
dependency_graph:
  requires:
    - ytagent/agents/production.py (Plan 01 — audio pipeline, visual templates)
    - ytagent/tools/filesystem.py (ensure_channel_dirs)
    - ytagent/db/schema.py (videos, visual_log tables)
    - ytagent/config/models.py (ProductionConfig)
    - ytagent/agents/fixtures/production_fixture.json
    - ytagent/agents/fixtures/production_audio.wav
  provides:
    - ProductionAgent.produce(video_id) — full video assembly pipeline
    - ProductionAgent._make_caption_clips(word_timings) — karaoke TextClips
    - ProductionAgent._make_scene_moviepy_clip(scene_visual_dict) — ImageClip with Ken Burns
    - ProductionAgent._mix_audio(narration_path, sfx_path) — CompositeAudioClip
    - ProductionAgent._make_cta_overlay(cta_text, video_duration) — end-card TextClip
  affects:
    - ytagent/agents/production.py (315 lines added across 5 methods)
tech_stack:
  added:
    - moviepy (CompositeVideoClip, concatenate_videoclips, ImageClip, TextClip, AudioFileClip, CompositeAudioClip — all lazy imports)
    - PIL.Image (numpy array bridge for scene visuals)
    - ffprobe subprocess call (VIDP-07 output validation)
    - collections.Counter (dominant template detection)
  patterns:
    - All moviepy imports lazy inside method bodies — avoids ImportError in $0 dev mode
    - Mock mode: fixture JSON + fixture WAV copy, no moviepy/kokoro/whisper called
    - ffprobe JSON output parsing for duration + audio stream validation
    - Ken Burns zoom via clip.transform(zoom_fn) with PIL resize+center-crop per frame
key_files:
  created: []
  modified:
    - ytagent/agents/production.py (Task 1 commit 4e374c8, Task 2 commit 405ab8f)
decisions:
  - "All moviepy imports remain lazy inside each method body — consistent with Plan 01 pattern for kokoro/whisper/soundfile; avoids ImportError when moviepy not installed"
  - "Ken Burns zoom implemented via clip.transform() (not image_transform()) — image_transform not present in moviepy 2.2.1; transform() with get_frame pattern is the correct API"
  - "produce() uses channel_id from DB row (not self.channel_id) for script path resolution — ensures correct namespacing when agent channel_id might differ from video's channel_id"
  - "dominant template calculated via Counter.most_common(1) over scene_visuals — single log entry per video as per Plan 01 decision"
  - "json imported locally inside produce() to avoid shadowing stdlib json at module level"
metrics:
  duration_minutes: 2
  completed_date: "2026-03-27"
  tasks_completed: 2
  files_created: 0
  files_modified: 1
---

# Phase 04 Plan 02: Video Assembly Pipeline Summary

MoviePy-based video assembly: produce() wires karaoke captions, SFX audio mixing, Ken Burns scene visuals, and CTA outro into a validated 1080x1920 MP4 exported via libx264/aac.

## Tasks Completed

| Task | Name | Commit | Files |
|------|------|--------|-------|
| 1 | Video assembly — caption clips, SFX audio mixing, and scene compositing | 4e374c8 | ytagent/agents/production.py |
| 2 | produce() entry point — full pipeline orchestration, validation, and export | 405ab8f | ytagent/agents/production.py |

## What Was Built

**Task 1 — Four video assembly helper methods** added to ProductionAgent:

- `_make_caption_clips(word_timings)`: Converts Whisper word dicts to moviepy TextClips. Each word rendered with Arial Bold 72px, white fill, black stroke (width=3), positioned at `caption_y_position=0.65` (65% down the frame). Minimum word duration is 50ms. All moviepy imports lazy.

- `_make_scene_moviepy_clip(scene_visual_dict)`: Opens PNG scene image, resizes to 1080x1920 via PIL LANCZOS, converts to numpy array for ImageClip. For `ken_burns` template, applies a slow zoom from 1.0x to 1.15x via `clip.transform()` with per-frame PIL resize + center crop.

- `_mix_audio(narration_path, sfx_path)`: Loads narration WAV as AudioFileClip. If SFX file exists and is non-empty, caps it at 0.5s and creates CompositeAudioClip([sfx, narration]). Otherwise returns narration directly. Total duration is always narration.duration.

- `_make_cta_overlay(cta_text, video_duration)`: Creates TextClip (font_size=56, white/black stroke) at 50% y-position, starting at `video_duration - 3.0` for 3 seconds. Defaults to "Follow for more" when cta_text is empty/None.

**Task 2 — produce(video_id) entry point**:

14-step orchestration method that is the complete audio-to-video pipeline:

1. Queries DB for `topic_slug` and `channel_id`; raises FileNotFoundError if script JSON absent
2. Mock mode: copies fixture WAV, returns fixture JSON (no moviepy/kokoro/whisper)
3. `generate_audio()` — Kokoro TTS (or fixture fallback) to WAV
4. `generate_captions()` — Whisper word timings (or mock 5-word list)
5. `make_scene_visual()` per script line with even duration split
6. `concatenate_videoclips()` + optional Ken Burns per scene
7. `_mix_audio()` for narration + SFX
8. `_make_caption_clips()` for karaoke word overlays
9. `_make_cta_overlay()` for end-card text
10. `CompositeVideoClip([video_with_audio] + captions + [cta], size=(1080, 1920))`
11. `write_videofile()` with libx264/aac/ultrafast/fps=30/logger=None
12. ffprobe validation: file >100KB, duration 50-62s, audio stream present
13. `_log_template_type()` with dominant template (Counter.most_common)
14. Cleanup scene temp dir; return metadata dict

## Deviations from Plan

### Auto-fixed Issues

None — plan executed exactly as written.

### Plan Notes

**Ken Burns API clarification:** Plan noted to "verify which API exists in moviepy 2.2.1." Used `clip.transform(zoom_fn)` (not `image_transform`) — this is the correct moviepy 2.x API. The `transform()` method accepts a callable `(get_frame, t) -> frame` which allows per-frame PIL operations for the zoom effect.

## Known Stubs

None — produce() is fully implemented. Mock mode uses fixture data, not stubs. All methods are wired to real operations (with mock fallback via BaseAgent._mock flag).

## Self-Check: PASSED
