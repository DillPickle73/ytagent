---
status: partial
phase: 04-audio-video-production
source: [04-VERIFICATION.md]
started: 2026-03-28T00:00:00Z
updated: 2026-03-28T00:00:00Z
---

## Current Test

[awaiting human testing]

## Tests

### 1. Full production run with real dependencies
expected: Run produce(video_id) with Kokoro + espeak-ng + MoviePy + ffmpeg installed. Should generate a 50-62s 1080x1920 MP4 with synced narration, karaoke captions, SFX intro, and CTA overlay.
result: [pending]

### 2. Ken Burns zoom visual quality
expected: Slow 1.0x to 1.15x zoom over clip duration without judder or crop artifacts in rendered video.
result: [pending]

### 3. FLUX.1-schnell image generation with HF_TOKEN
expected: Cinematic 9:16 still generated and saved to scene PNG path for ken_burns template when HF_TOKEN is configured.
result: [pending]

## Summary

total: 3
passed: 0
issues: 0
pending: 3
skipped: 0
blocked: 0

## Gaps
