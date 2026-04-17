---
phase: 8
slug: wan2gp-video-clip-integration
status: draft
nyquist_compliant: false
wave_0_complete: false
created: 2026-04-16
---

# Phase 8 — Validation Strategy

> Per-phase validation contract for feedback sampling during execution.
> Derived from `08-RESEARCH.md` §Validation Architecture.

---

## Test Infrastructure

| Property | Value |
|----------|-------|
| **Framework** | pytest 8.x |
| **Config file** | `pytest.ini` (exists — `testpaths = tests`, `pythonpath = .`) |
| **Quick run command** | `pytest tests/test_production.py -x` |
| **Full suite command** | `pytest tests/ -x` |
| **Estimated runtime** | ~45s quick, ~3m full (integration marker gated behind GPU) |

---

## Sampling Rate

- **After every task commit:** Run `pytest tests/test_production.py -x`
- **After every plan wave:** Run `pytest tests/ -x`
- **Before `/gsd-verify-work`:** Full suite green + one manual GPU-backed integration run of `tests/integration/test_production_wan2gp.py -m integration`
- **Max feedback latency:** 60s for quick, 3m for full

---

## Per-Task Verification Map

> Rows are seeded from the phase requirements. The planner will refine `Task ID` / `Plan` / `Wave` columns when PLAN.md files land; do not hand-edit task IDs here.

| Task ID | Plan | Wave | Requirement | Threat Ref | Secure Behavior | Test Type | Automated Command | File Exists | Status |
|---------|------|------|-------------|------------|-----------------|-----------|-------------------|-------------|--------|
| TBD | TBD | 0 | VIDG-01 | T-08-01 | `Wan2gpClient.connect()` raises clean `Wan2gpUnavailable` when `WAN2GP_ROOT` missing/invalid; `close()` is idempotent | unit (mock) | `pytest tests/agents/test_wan2gp_client.py -x` | ❌ W0 | ⬜ pending |
| TBD | TBD | 0 | VIDG-01 | T-08-02 | `WAN2GP_ROOT` is `Path.resolve()`-ed and must contain `wgp.py` before any `sys.path.insert` | unit | `pytest tests/agents/test_wan2gp_client.py::test_wan2gp_root_traversal_rejected -x` | ❌ W0 | ⬜ pending |
| TBD | TBD | 1 | VIDG-02 | — | `produce()` with wan2gp available generates one MP4 per script line, each ~10s, 720x1280 | integration (GPU) | `pytest tests/integration/test_production_wan2gp.py -m integration -x` | ❌ W0 | ⬜ pending |
| TBD | TBD | 1 | VIDG-03 | — | Concatenated final video passes ffprobe: 720x1280 video stream, audio present, 50-62s duration | integration | `pytest tests/integration/test_production_wan2gp.py::test_final_video_valid -x` | ❌ W0 | ⬜ pending |
| TBD | TBD | 1 | VIDG-04 | — | Pillow fallback produces 720x1280 when `WAN2GP_ROOT` absent or `USE_AI_VIDEO=False`; asserts `img.size == (720, 1280)` | unit | `pytest tests/test_production.py::test_generate_pillow_fallback_creates_image -x` | ✅ (needs resize assertion update) | ⬜ pending |
| TBD | TBD | 1 | VIDG-04 | — | Full `produce()` completes at $0 in mock mode | unit | `pytest tests/test_production.py::test_produce_mock_returns_fixture -x` | ✅ | ⬜ pending |
| TBD | TBD | 1 | VIDG-05 | — | Final MP4 is exactly 720x1280 per ffprobe | integration | part of `test_final_video_valid` | ❌ W0 | ⬜ pending |
| TBD | TBD | 0 | CONF-02 | T-08-03 | `Wan2gpConfig` Pydantic model parses defaults + env overrides; `b_roll_text` length-capped to 200 chars and prompt-injection-stripped | unit | `pytest tests/config/test_wan2gp_config.py -x` | ❌ W0 | ⬜ pending |
| TBD | TBD | 2 | VIDG-01 | — | After `produce()` returns, GPU memory delta ≈ 0 (session closed cleanly) | integration | `pytest tests/integration/test_production_wan2gp.py::test_no_gpu_leak -x` | ❌ W0 | ⬜ pending |

*Status: ⬜ pending · ✅ green · ❌ red · ⚠️ flaky*

---

## Observable Signals per Success Criterion

**SC1 — wan2gp path, one clip per script line, 720x1280:**
- Observable: `data/{channel_id}/renders/{slug}_scenes/scene_<i>.mp4` exists for each script line; each ≥100KB, duration 9-11s
- Capture: `ffprobe -v quiet -show_format -print_format json scene_<i>.mp4` → assert `duration` in [9.0, 11.0]
- Gap risk: wan2gp may emit clips at unexpected fps; add `fps` probe and assert 24 ± 1

**SC2 — Pillow fallback, $0, wan2gp unavailable:**
- Observable: `produce()` returns `mock=False, video_path=<path>` with `WAN2GP_ROOT=""` in env and `USE_AI_VIDEO=False`
- Capture: `WAN2GP_ROOT="" USE_AI_VIDEO=False YTAGENT_MOCK=0 pytest tests/test_production.py::test_produce_pillow_fallback -x`
- Gap risk: Fallback may still emit 1080x1920 if resize migration missed — explicitly assert `Image.open(path).size == (720, 1280)`

**SC3 — Flask UI playback with captions + SFX + CTA:**
- Observable: `ffprobe` on output MP4 shows video 720x1280, audio stream present, 50 ≤ duration ≤ 62
- Capture: `ffprobe -v quiet -print_format json -show_streams -show_format {output}` → assert width=720, height=1280, audio stream count ≥ 1
- Gap risk: Caption TextClip y-position was calibrated for 1920px; at 1280px captions may clip out of frame — add pixel-sample assertion at y=1100 to detect blank frames

**SC4 — wan2gp session closes cleanly, no GPU leak:**
- Observable: `nvidia-smi --query-compute-apps=pid,used_memory` shows no YTAgent PID after `produce()` returns
- Capture: pytest fixture wraps `produce()`, compares pre/post memory; assert delta < 50MB
- Gap risk: On Windows `nvidia-smi` may not be on PATH — fallback to polling `torch.cuda.memory_allocated()` in teardown

---

## Wave 0 Requirements

- [ ] `tests/agents/test_wan2gp_client.py` — stubs for VIDG-01 (connect/close lifecycle, graceful failure, path-traversal rejection)
- [ ] `tests/integration/test_production_wan2gp.py` — stubs + `@pytest.mark.integration` for VIDG-02, VIDG-03, VIDG-05 (GPU required)
- [ ] `tests/config/test_wan2gp_config.py` — stubs for CONF-02 (Pydantic defaults + env overrides + b_roll sanitization)
- [ ] Update `tests/test_production.py::test_generate_pillow_fallback_creates_image` — change assertion to `img.size == (720, 1280)`
- [ ] `conftest.py` addition — shared fixture `gpu_memory_baseline()` used by integration tests
- [ ] Verify all 130 existing production tests still green after 720x1280 resize

---

## Manual-Only Verifications

| Behavior | Requirement | Why Manual | Test Instructions |
|----------|-------------|------------|-------------------|
| Real LTX-2 clip quality (motion coherence, not garbled) | VIDG-02 | Subjective quality judgment — no automated perceptual metric in-scope | Run `python -m ytagent.cli produce-demo --seed 42`; open `data/_demo/renders/*.mp4` in VLC; confirm subject stays coherent for all 10s |
| Flask UI approval page renders the final MP4 | SC3 | Browser rendering behavior can't be unit-tested | `python -m ytagent.ui`; open <http://localhost:5000/approve/{latest_id}>; confirm video plays with captions visible and audio intact |
| No orphan wan2gp subprocess after `produce()` returns on user's GPU | SC4 | User's GPU VRAM / driver version dependent | Run `nvidia-smi` after `produce()`; confirm no `python.exe` row remains |

---

## Validation Sign-Off

- [ ] All tasks have `<automated>` verify or Wave 0 dependencies
- [ ] Sampling continuity: no 3 consecutive tasks without automated verify
- [ ] Wave 0 covers all MISSING references (`test_wan2gp_client.py`, `test_production_wan2gp.py`, `test_wan2gp_config.py`)
- [ ] No watch-mode flags in commands
- [ ] Feedback latency < 60s (quick) / 180s (full)
- [ ] `nyquist_compliant: true` set in frontmatter after planner fills Task IDs

**Approval:** pending
