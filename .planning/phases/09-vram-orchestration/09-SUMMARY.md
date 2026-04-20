# Phase 9 — VRAM Orchestration & Integration

**Status:** Complete
**Completed:** 2026-04-20
**Requirements:** VRAM-01, VRAM-02, VRAM-03

## What shipped

1. **Pipeline reorder** (`ytagent/db/state_machine.py`, `ytagent/orchestrator.py`):
   new adjacency is `QUEUED → SCRIPTED → SEO_DONE → PRODUCED → PENDING_APPROVAL`.
   Retry edges: `FAILED_PRODUCTION → SEO_DONE`, `FAILED_SEO → SCRIPTED`.
   REJECTED gains `SEO_DONE` as a valid re-entry point.

2. **`ytagent/tools/vram.py`**: `unload_lm_studio_model(enabled, timeout_s, model=None)`
   shells out to `lms unload` and swallows all failure modes — `FileNotFoundError`,
   `TimeoutExpired`, nonzero exit, generic `OSError` — returning a bool so the
   orchestrator can warn and continue.

3. **Orchestrator wiring**: at the `SEO_DONE → PRODUCED` boundary, the
   orchestrator calls the unload and logs `VRAM handoff: unload_ok={bool}`.
   Pipeline proceeds whether unload succeeded or not.

4. **Config**: `AgentsConfig.lm_studio_unload_enabled` (default True) and
   `lm_studio_unload_timeout_s` (default 10.0s).

## Commits

- `00ea7611` — Task 1: state-machine reorder + 6 new regression tests
- `0a2a573`  — Task 2: orchestrator PIPELINE_STAGES + STAGE_FAIL_MAP reorder + 2 new tests + 3 collateral test fixtures updated
- `cea67c2`  — Task 3: AgentsConfig unload fields
- `db0e87b`  — Task 4: `ytagent/tools/vram.py` with 7 branch tests
- `c5f59db`  — Task 5: orchestrator handoff wiring + 3 integration tests

Total new tests: 18. Full suite: 190 passed, 3 skipped (GPU-bound integration).

## E2E smoke procedure

Run with a real LM Studio + real wan2gp. Expected wall time: 5–10 minutes.

### Prereqs
- LM Studio running at `http://localhost:1234/v1` with Gemma 4 loaded
- `lms` on PATH (verify: `lms --help`)
- `WAN2GP_ROOT` and `WAN2GP_PYTHON` exported, both resolving to valid paths
- `USE_AI_VIDEO=True` in config or env
- `nvidia-smi` available in a second terminal

### Steps
1. In terminal A: `nvidia-smi -l 2` (refresh every 2s)
2. In terminal B: `YTAGENT_MOCK=0 python -m ytagent run --topic <slug>`
3. Watch terminal B log for, in order:
   - `[script] call complete`
   - `[seo_thumbnail] call complete`
   - `[orchestrator] VRAM handoff: unload_ok=True; starting production`
   - `[wan2gp] Connected`
   - `[wan2gp] Generated clip` (one line per script sentence)
   - `[orchestrator] Video {id} reached state: PENDING_APPROVAL`
4. In terminal A confirm: after the handoff log line, GPU memory drops before
   wan2gp ramps it back up.

### Pass criteria
- No `CUDA out of memory` anywhere in terminal B output.
- Exactly one `VRAM handoff` line per video.
- Final state is `PENDING_APPROVAL` (not `FAILED_PRODUCTION`).

### Graceful-degradation check
Repeat step 2 with `lms` removed from PATH. Expected:
- `[vram] \`lms\` CLI not on PATH; skipping unload` warning
- `VRAM handoff: unload_ok=False` log line
- Pipeline still reaches `PENDING_APPROVAL` (video may OOM if VRAM is tight,
  but the pipeline itself does not crash on the handoff step).

## Known limitations

- `lms unload --all` evicts every loaded model; users who keep multiple
  models resident in LM Studio for reasons unrelated to YTAgent will want
  `lm_studio_unload_enabled=False` and a manual unload workflow.
- Next LLM call after unload re-loads Gemma 4 — ~30s cost once per pipeline
  cycle. Acceptable vs. the OOM alternative.

## References

- Spec: `docs/superpowers/specs/2026-04-19-phase9-vram-orchestration-design.md`
- Plan: `docs/superpowers/plans/2026-04-20-phase9-vram-orchestration.md`
