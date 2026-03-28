---
status: partial
phase: 04-audio-video-production
source: [04-VERIFICATION.md]
started: 2026-03-28T00:00:00Z
updated: 2026-03-28T00:00:00Z
---

## Current Test

[awaiting FLUX.1 test]

## Tests

### 1. Full production run with real dependencies
expected: Run produce(video_id) with Kokoro + espeak-ng + MoviePy + ffmpeg installed. Should generate a 50-62s 1080x1920 MP4 with synced narration, karaoke captions, SFX intro, and CTA overlay.
result: passed — 56.0s MP4 rendered successfully with all components. Caption clipping fixed (switched to fixed-size TextClip boxes). SFX intro is silent placeholder (by design).

### 2. Ken Burns zoom visual quality
expected: Slow 1.0x to 1.15x zoom over clip duration without judder or crop artifacts in rendered video.
result: passed — user confirmed visual quality looks good after render review.

### 3. FLUX.1-schnell image generation with HF_TOKEN
expected: Cinematic 9:16 still generated and saved to scene PNG path for ken_burns template when HF_TOKEN is configured.
result: [pending] — requires free HuggingFace account + HF_TOKEN

## Summary

total: 3
passed: 2
issues: 0
pending: 1
skipped: 0
blocked: 0

## Gaps
