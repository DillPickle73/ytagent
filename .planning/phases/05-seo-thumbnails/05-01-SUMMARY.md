---
phase: 05-seo-thumbnails
plan: 01
subsystem: seo-thumbnail-agent
tags: [seo, thumbnail, state-machine, orchestrator, tool-use, pillow, flux]
dependency_graph:
  requires: [04-audio-video-production/04-03]
  provides: [SeoThumbnailAgent, SEO_THUMBNAIL_TOOL, seo_thumbnail_fixture]
  affects: [ytagent/orchestrator.py, ytagent/db/state_machine.py]
tech_stack:
  added: []
  patterns: [tool-use-structured-output, lazy-imports, pillow-fallback, flux-thumbnail]
key_files:
  created:
    - ytagent/agents/seo_thumbnail.py
    - ytagent/agents/fixtures/seo_thumbnail_fixture.json
  modified:
    - ytagent/db/state_machine.py
    - ytagent/orchestrator.py
    - tests/db/test_state_machine.py
    - tests/test_orchestrator.py
decisions:
  - "Combined SEO+Thumbnail into single agent (D-01): one Claude tool_use call for all metadata"
  - "THUMBNAILED/FAILED_THUMBNAIL states removed: pipeline now PRODUCED -> SEO_DONE directly"
  - "FAILED_SEO retries from PRODUCED (not THUMBNAILED) after state collapse"
  - "Pillow fallback always available for $0 dev mode — FLUX.1 skipped when HF_TOKEN absent"
metrics:
  duration: 4m
  completed_date: "2026-03-28"
  tasks_completed: 2
  files_modified: 6
---

# Phase 05 Plan 01: SeoThumbnailAgent + State Machine Refactor Summary

**One-liner:** Combined SEO+Thumbnail agent with Claude tool_use, yt-dlp competitor context, FLUX.1-schnell + Pillow fallback, and collapsed state machine (PRODUCED -> SEO_DONE).

## Tasks Completed

| Task | Name | Commit | Files |
|------|------|--------|-------|
| 1 | State machine refactor + orchestrator update + fix existing tests | 1a7baa2 | state_machine.py, orchestrator.py, seo_thumbnail.py (stub), test_state_machine.py, test_orchestrator.py |
| 2 | SeoThumbnailAgent implementation + fixture | 7186f2b | seo_thumbnail.py (full), seo_thumbnail_fixture.json |

## What Was Built

**State machine refactor (Task 1):**
- Removed `THUMBNAILED` and `FAILED_THUMBNAIL` from `PipelineState` enum
- Collapsed `PRODUCED -> THUMBNAILED -> SEO_DONE` into `PRODUCED -> SEO_DONE`
- Updated `TRANSITIONS`: `PRODUCED` now goes directly to `[SEO_DONE, FAILED_SEO]`
- `FAILED_SEO` now retries from `PRODUCED` (previously retried from `THUMBNAILED`)
- Removed old `thumbnail` and `seo` stub stages from `PIPELINE_STAGES`; replaced with single `seo_thumbnail` stage
- Updated `STAGE_FAIL_MAP`: `PRODUCED -> FAILED_SEO`
- All 12 existing tests updated and passing

**SeoThumbnailAgent (Task 2):**
- `SEO_THUMBNAIL_TOOL` dict: forces structured output for `title_a`, `title_b`, `description`, `tags` (15), `hashtags` (3), `thumbnail_prompt`, `thumbnail_text`
- Two title variants per D-07/D-08: curiosity-gap (`title_a`) + informational intrigue (`title_b`), both <=70 chars
- `_fetch_competitor_data()`: yt-dlp `ytsearch10:` query, graceful degradation on failure
- `_call_claude()`: Claude tool_use with BACKOFF/RETRYABLE retry pattern (same as ScriptAgent)
- `_generate_thumbnail()`: FLUX.1-schnell via HuggingFace → Pillow fallback
- `_generate_flux_thumbnail()`: lazy `huggingface_hub` + `PIL` imports, resizes to exactly 1280x720
- `_generate_pillow_thumbnail()`: dark gradient canvas, accent bar (bottom 8%), centered white text with stroke_width=4
- `ACCENT_COLORS` mapping: topic keyword → accent color (crime/scandal=red, tech/ai=blue, money/finance=green, billion=gold, default=purple)
- Saves `data/{channel_id}/metadata/{topic_slug}.json` and `data/{channel_id}/thumbnails/{topic_slug}.png`
- Fixture: `seo_thumbnail_fixture.json` with exactly 15 tags, 3 hashtags, 2 title variants

## Deviations from Plan

None - plan executed exactly as written.

## Known Stubs

None - SeoThumbnailAgent is fully implemented. Mock mode uses fixture for $0 dev testing.

## Self-Check: PASSED

Files created/modified exist:
- FOUND: ytagent/agents/seo_thumbnail.py
- FOUND: ytagent/agents/fixtures/seo_thumbnail_fixture.json
- FOUND: ytagent/db/state_machine.py (modified)
- FOUND: ytagent/orchestrator.py (modified)

Commits exist:
- FOUND: 1a7baa2 (Task 1)
- FOUND: 7186f2b (Task 2)

Tests: 12 passed, 0 failed.
