---
phase: 08-wan2gp-video-clip-integration
plan: 02
subsystem: config + production
tags: [config, pydantic, video, resolution, VIDG-04, VIDG-05, CONF-02]
dependency_graph:
  requires:
    - 08-01  # Wave 0 gates (settings schema + venv compat)
  provides:
    - Wan2gpConfig Pydantic model (consumed by 08-03 Wan2gpClient + 08-04 produce())
    - 720x1280 Pillow fallback (consumed by 08-04 composite rewire)
    - CONF-02 test coverage
  affects:
    - ytagent/config/models.py (schema surface for Phase 8)
    - ytagent/agents/production.py (fallback resolution)
    - CLAUDE.md (constraint line)
tech_stack:
  added: []
  patterns:
    - Pydantic sub-config pattern (AppConfig.wan2gp mirrors existing AgentsConfig/ProductionConfig)
    - model_config extra=forbid on Wan2gpConfig to harden unknown-field rejection
key_files:
  created:
    - tests/config/test_wan2gp_config.py
  modified:
    - ytagent/config/models.py
    - config.yaml
    - .env.example
    - ytagent/agents/production.py
    - tests/test_production.py
    - CLAUDE.md
decisions:
  - Skipped requirements.txt edits: 08-01 Task 2 verdict was `version-conflict` with subprocess pivot, so wan2gp deps stay in the wan2gp conda env — nothing to add to YTAgent venv
  - Used `model_config = {"extra": "forbid"}` for Wan2gpConfig to satisfy the unknown-field ValidationError test (plan behavior Test 6)
  - Kept `_make_scene_moviepy_clip`'s internal `img.resize((1080, 1920))` untouched per plan scope — 08-04 owns the composite resize; this preserves all 130 existing tests at the current composite size
metrics:
  duration_seconds: 253
  completed_date: "2026-04-17"
  tasks_completed: 3
  tests_added: 6
  tests_total_after: 136
---

# Phase 8 Plan 2: Config + Pillow 720x1280 Summary

Land the Phase 8 config surface (Wan2gpConfig) and the $0 fallback resolution change (720x1280) in isolation, with zero churn to `produce()` — Wan2gpClient (08-03) and produce() integration (08-04) can now consume `config.wan2gp` without scope pressure.

## What Was Built

### Task 1 — Wan2gpConfig + config.yaml + .env.example (commit 7886572)

- `ytagent/config/models.py`: added `Wan2gpConfig` class with `extra="forbid"` and 11 fields matching RESEARCH spec (enabled=False, root_path="", model_type="ltx2_distilled", resolution="720x1280", video_length=241, num_inference_steps=8, guidance_scale=3.0, seed=-1, output_dir="", negative_prompt default, generation_timeout_s=180). Wired into `AppConfig.wan2gp`.
- `config.yaml`: appended a documented `wan2gp:` block with all defaults commented for discovery.
- `.env.example`: expanded the existing single-line `WAN2GP_ROOT=` block into three documented vars — `WAN2GP_ROOT`, `USE_AI_VIDEO`, `WAN2GP_MODEL`.
- `requirements.txt`: no changes. 08-01 verdict was `version-conflict` with a subprocess pivot (see 08-VENV-COMPAT.md), so wan2gp deps stay in the wan2gp conda env — nothing needs to land in YTAgent's venv.

Verification: `python -c "from ytagent.config.models import AppConfig, Wan2gpConfig; c=AppConfig(); assert c.wan2gp.resolution=='720x1280'"` exits 0. Loader smoke: `load_config().wan2gp` prints the full repr with defaults.

### Task 2 — Pillow 720x1280 + test assertion + CLAUDE.md (commit deb6d93)

- `ytagent/agents/production.py::_generate_pillow_fallback`: one-line change `W, H = 720, 1280` (was `1080, 1920`). Hardcoded ken_burns/data_viz/abstract coordinates intentionally left unchanged — Pillow fallback visual polish at the smaller canvas is out of scope per plan.
- `tests/test_production.py::test_generate_pillow_fallback_creates_image`: assertion updated to `img.size == (720, 1280)` for all 4 template types.
- `CLAUDE.md`: `Video format` constraint line updated from `1080x1920` to `720x1280`.

Note: `_make_scene_moviepy_clip` at line 697-698 still upscales PNGs to `(1080, 1920)` — this is intentional. 08-04 owns the composite resize; preserving the current composite size keeps all 130 existing production tests green without touching `produce()`.

### Task 3 — CONF-02 Pydantic + loader tests (commit 5d8b7ab)

- `tests/config/test_wan2gp_config.py`: 6 tests covering
  1. `Wan2gpConfig()` defaults match RESEARCH spec
  2. `AppConfig.wan2gp` sub-config integration
  3. Empty yaml → all defaults
  4. yaml overrides specific fields, untouched fields retain defaults
  5. Unknown fields raise `ValidationError` (enforced by `extra=forbid`)
  6. Permissive `video_length` negative behavior documented (Wan2gpClient must guard at runtime)

Sanitizer tests remain in 08-03 scope (`tests/agents/test_wan2gp_client.py`) because the sanitizer lives in `ytagent/agents/wan2gp_client.py`.

## Wan2gpConfig Defaults As Committed

| Field | Default | Notes |
|-------|---------|-------|
| `enabled` | `False` | USE_AI_VIDEO equivalent; False = Pillow fallback |
| `root_path` | `""` | WAN2GP_ROOT env overrides at consumer (08-04) |
| `model_type` | `"ltx2_distilled"` | maps to wan2gp preset resolver |
| `resolution` | `"720x1280"` | LTX-2 native portrait |
| `video_length` | `241` | frames @ 24fps ≈ 10.04s per clip |
| `num_inference_steps` | `8` | distilled model default |
| `guidance_scale` | `3.0` | LTX-2 default CFG |
| `seed` | `-1` | random |
| `output_dir` | `""` | empty = use data/{channel_id}/renders/clips/ |
| `negative_prompt` | `"text, watermark, logo, subtitle, blurry, low quality"` | standard video negative |
| `generation_timeout_s` | `180` | per-clip budget; exceed = fall back to Pillow |

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 2 - Missing critical functionality] Wan2gpConfig unknown-field rejection required explicit `extra=forbid`**
- **Found during:** Task 1 / Task 3 coverage
- **Issue:** Plan Test 6 required `ValidationError` on unknown fields, but Pydantic BaseModel is permissive by default (unknown fields silently accepted in some configurations).
- **Fix:** Added `model_config = {"extra": "forbid"}` to `Wan2gpConfig`. Applies only to this sub-config; AppConfig and other sub-configs unchanged.
- **Files modified:** `ytagent/config/models.py`
- **Commit:** `7886572`

### Plan Scope Decisions (documented, not deviations)

- **requirements.txt not modified.** Plan says: "If 08-01 Task 2 Verdict was 'OK', skip requirements.txt." The actual verdict was `version-conflict`. Per 08-01 SUMMARY and 08-VENV-COMPAT.md, the subprocess pivot means wan2gp deps stay in the wan2gp conda env — none cross into YTAgent's venv. No requirements.txt edits were made.

## Confirmation

- All 130 existing tests + 6 new CONF-02 tests = **136 passed** (pytest tests/ -x)
- `grep -n "class Wan2gpConfig" ytagent/config/models.py` → 1 line
- `grep -n "wan2gp: Wan2gpConfig" ytagent/config/models.py` → 1 line
- `grep -n "W, H = 720, 1280" ytagent/agents/production.py` → 1 line
- `grep -n "W, H = 1080, 1920" ytagent/agents/production.py` → 0 lines
- `grep -q "^wan2gp:" config.yaml` → success
- `grep -q "^USE_AI_VIDEO=" .env.example` → success
- `grep -q "^WAN2GP_MODEL=" .env.example` → success
- `grep -n "Video format.*720x1280" CLAUDE.md` → 1 line

## Handoff Notes for Downstream Plans

- **08-03 (Wan2gpClient, subprocess pivot):** Consume `config.wan2gp.python_path` is NOT yet defined on Wan2gpConfig — 08-03 will add it as part of the subprocess rewrite. The current Wan2gpConfig carries everything needed for the in-process settings dict; 08-03's subprocess worker reads the same dict verbatim.
- **08-04 (produce() integration):** The composite resize `CompositeVideoClip(size=(720, 1280))` and the removal of `_make_scene_moviepy_clip`'s upscale to (1080, 1920) both remain 08-04's responsibility. This plan deliberately left them alone to keep all 130 existing production tests green.

## Requirements Status

- **CONF-02:** SATISFIED — Pydantic model + yaml + env documentation + test coverage
- **VIDG-04:** PARTIALLY SATISFIED — Pillow fallback now emits 720x1280; full "wan2gp unavailable → fallback runs end-to-end" assertion lives in 08-04
- **VIDG-05:** PARTIALLY SATISFIED — fallback is 720x1280; full pipeline at 720x1280 is 08-04

## Known Stubs

None. No stubs introduced — Wan2gpConfig is a pure schema surface; Pillow fallback already produces non-empty PNGs at the new size.

## Self-Check: PASSED

- FOUND: ytagent/config/models.py (class Wan2gpConfig, wan2gp field)
- FOUND: config.yaml (wan2gp: block)
- FOUND: .env.example (WAN2GP_ROOT, USE_AI_VIDEO, WAN2GP_MODEL)
- FOUND: ytagent/agents/production.py (W, H = 720, 1280)
- FOUND: tests/test_production.py (assert img.size == (720, 1280))
- FOUND: tests/config/test_wan2gp_config.py (6 test functions)
- FOUND: CLAUDE.md (Video format: 720x1280)
- FOUND: commit 7886572 (Task 1)
- FOUND: commit deb6d93 (Task 2)
- FOUND: commit 5d8b7ab (Task 3)
