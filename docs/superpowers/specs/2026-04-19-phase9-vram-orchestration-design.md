# Phase 9 — VRAM Orchestration & Integration

**Date:** 2026-04-19
**Milestone:** v2.0 Local-First Pipeline (final phase)
**Depends on:** Phase 7 (LLM backend), Phase 8 (wan2gp video)
**Requirements covered:** VRAM-01, VRAM-02, VRAM-03

## Problem

The v2.0 pipeline has two GPU-heavy consumers — Gemma 4 (via LM Studio) for
script and SEO generation, and LTX-2 (via wan2gp subprocess) for video clips.
On a consumer GPU they cannot coexist in VRAM. The roadmap declares simultaneous
use out of scope and mandates a sequential handoff. Today the orchestrator
interleaves them: `script → production → seo_thumbnail`. After production,
wan2gp's subprocess exit releases VRAM cleanly — but while production runs, LM
Studio's model is still resident, producing the OOM risk this phase must fix.

## Goal

A full pipeline cycle (research → script → SEO → production → approval)
completes without OOM on a single consumer GPU. The orchestrator finishes all
LLM work, explicitly unloads the LM Studio model, then starts wan2gp. If the
unload command fails, the pipeline logs a warning and continues.

## Non-goals

- Multi-GPU orchestration
- Dynamic VRAM polling (`nvidia-smi`) or adaptive thresholds
- Preemptive model swaps during idle time
- Replacing wan2gp's subprocess lifecycle — that already releases VRAM via
  process exit (see `ytagent/agents/wan2gp_client.py:13-17`)
- Changing LM Studio's bundled model — the user controls the loaded model

## Architecture

Three small, independent changes:

### 1. Pipeline reorder (satisfies VRAM-01)

Move SEO before production so both LLM stages complete before any video work
starts. State names stay the same — only adjacency changes.

| Before                         | After                          |
|--------------------------------|--------------------------------|
| `QUEUED → SCRIPTED`            | `QUEUED → SCRIPTED`            |
| `SCRIPTED → PRODUCED`          | `SCRIPTED → SEO_DONE`          |
| `PRODUCED → SEO_DONE`          | `SEO_DONE → PRODUCED`          |
| `SEO_DONE → PENDING_APPROVAL`  | `PRODUCED → PENDING_APPROVAL`  |

Files touched:
- `ytagent/orchestrator.py` — reorder `PIPELINE_STAGES` and update
  `STAGE_FAIL_MAP` so `SEO_DONE → FAILED_PRODUCTION` is reachable.
- `ytagent/db/state_machine.py` — update `TRANSITIONS` so the new adjacency is
  valid, and repoint the retry edges:
  - `FAILED_PRODUCTION` now retries from `SEO_DONE` (was `SCRIPTED`)
  - `FAILED_SEO` now retries from `SCRIPTED` (was `PRODUCED`)
- `REJECTED` still permits reentry at multiple points; no change needed.

SEO agent today reads the script output, not the video. Confirmed by Phase 5
summaries and the fact that SEO runs before any thumbnail overlay needs video
frames. No data dependency broken by the reorder.

### 2. VRAM handoff tool (satisfies VRAM-02 + VRAM-03)

New module `ytagent/tools/vram.py`:

```python
def unload_lm_studio_model(
    enabled: bool,
    timeout_s: float,
    model: str | None = None,
) -> bool:
    """Shell out to `lms unload` to evict the loaded model from GPU VRAM.

    Returns True on success, False on any failure. Never raises.
    """
```

- Invokes `lms unload --all` (or `lms unload <model>` when a specific model id
  is provided) via `subprocess.run(..., timeout=timeout_s, check=False)`.
- Returns False on: `FileNotFoundError` (`lms` not on PATH), nonzero exit,
  `subprocess.TimeoutExpired`, any unexpected `OSError`.
- Logs the outcome — `logger.info` on success, `logger.warning` on failure with
  the stderr tail for diagnosis.
- Skips and returns True when `enabled=False` (for unit tests and mock runs).
- Stdlib only — no new dependency.

Why `lms unload` and not a REST call: LM Studio ships `lms` with every install,
the command is stable across versions, and the OpenAI-compatible `/v1`
endpoints do not expose unload. We avoid guessing the right internal REST path.

### 3. Orchestrator integration

In `Orchestrator.process_video`, immediately before the `SEO_DONE → PRODUCED`
stage, call the handoff and log it:

```python
if from_state == PipelineState.SEO_DONE and agent_name == "production":
    unload_ok = unload_lm_studio_model(
        enabled=self.config.agents.lm_studio_unload_enabled,
        timeout_s=self.config.agents.lm_studio_unload_timeout_s,
        model=self.config.agents.lm_studio_model,
    )
    logger.info(
        f"[orchestrator] VRAM handoff: unload_ok={unload_ok}; starting production"
    )
```

No conditional flow based on `unload_ok` — we always proceed. That is the
VRAM-03 requirement expressed directly: warn and continue.

### 4. Config surface

Add two fields to `AgentsConfig` in `ytagent/config/models.py`:

```python
lm_studio_unload_enabled: bool = True
lm_studio_unload_timeout_s: float = 10.0
```

Default on. Disabled by tests that don't want to touch `lms`, and by users who
run LM Studio on a separate machine where `lms` isn't installed locally.

## Error handling

| Failure                                   | Behavior                                                        |
|-------------------------------------------|-----------------------------------------------------------------|
| `lms` not on PATH                         | `FileNotFoundError` caught, warn, continue                      |
| `lms unload` returns nonzero              | Warn with stderr tail, continue                                 |
| `lms unload` hangs past `timeout_s`       | Kill, warn, continue                                            |
| Production OOMs anyway                    | Propagates via existing `FAILED_PRODUCTION` retry path          |
| Mock mode (`YTAGENT_MOCK=1`)              | Handoff runs but `lms` likely absent — graceful degradation works |

## Testing

**Unit** — `tests/tools/test_vram.py`
- `test_unload_disabled_returns_true_without_subprocess`
- `test_unload_success_logs_info` (mock `subprocess.run` → returncode=0)
- `test_unload_missing_lms_returns_false` (`FileNotFoundError`)
- `test_unload_timeout_returns_false` (`subprocess.TimeoutExpired`)
- `test_unload_nonzero_exit_returns_false`

**Integration** — `tests/integration/test_vram_handoff.py`
- Build in-memory SQLite with a video at `SEO_DONE`. Monkeypatch
  `unload_lm_studio_model` to record calls. Run `process_video`. Assert:
  unload called exactly once, production agent called after, state lands on
  `PENDING_APPROVAL`.
- Second test with unload forced to return False — assert pipeline still
  reaches `PENDING_APPROVAL`.

**State-machine regression** — `tests/db/test_state_machine.py` (extend)
- `SCRIPTED → SEO_DONE` valid; `SCRIPTED → PRODUCED` no longer valid.
- `SEO_DONE → PRODUCED` valid.
- `FAILED_PRODUCTION → SEO_DONE` valid (retry target moved).
- `FAILED_SEO → SCRIPTED` valid (retry target moved).

**End-to-end smoke** — manual, documented in the phase SUMMARY
- Start LM Studio with Gemma 4 loaded, wan2gp available (`USE_AI_VIDEO=True`,
  `WAN2GP_ROOT`/`WAN2GP_PYTHON` set).
- Run `python -m ytagent run --topic <slug>`.
- Watch logs for: script done → seo done → `VRAM handoff: unload_ok=True` →
  production starts → `PENDING_APPROVAL`.
- Verify no CUDA OOM in the run log and that GPU memory drops between SEO and
  production start (observable via `nvidia-smi` in a second terminal).

## Plan structure

Anticipated plans for Phase 9 (writing-plans skill will finalize):

1. **09-01** — pipeline reorder: `state_machine.py` transitions + retry edges,
   `orchestrator.py` `PIPELINE_STAGES`, state-machine regression tests.
2. **09-02** — `ytagent/tools/vram.py` module + unit tests + config additions
   (`AgentsConfig.lm_studio_unload_*`).
3. **09-03** — orchestrator handoff call + integration test + end-to-end smoke
   procedure in the Phase 9 SUMMARY.

Each plan is small; 09-01 and 09-02 are independent and can proceed in
parallel. 09-03 depends on both.

## Success criteria (verifiable)

1. `tests/db/test_state_machine.py` passes with the new transitions — invalid
   legacy adjacency rejected, new adjacency accepted.
2. `tests/tools/test_vram.py` and `tests/integration/test_vram_handoff.py`
   pass.
3. A real end-to-end run with LM Studio + wan2gp completes without OOM and the
   orchestrator log contains a `VRAM handoff: unload_ok=True` line between the
   `SEO_DONE` transition and the `PRODUCED` transition.
4. An end-to-end run with `lms` removed from PATH completes successfully (video
   may still OOM depending on VRAM headroom, but the pipeline does not crash on
   the handoff step itself).

## Open questions / assumptions

- **A1** — `lms` is installed and on PATH in the dev environment. If not, the
  user will need to add `%LOCALAPPDATA%\LM-Studio\bin` (or equivalent) to PATH.
  The design accepts this as a user-environment responsibility; the pipeline
  degrades gracefully if it's missing.
- **A2** — The LM Studio model stays unloaded until the next LLM call. LM
  Studio's JIT loading re-loads on demand. For pipelines that run many videos
  in a row, the re-load cost is paid once per video cycle. That is acceptable
  given the OOM alternative.
- **A3** — wan2gp's existing `close()` path reliably releases VRAM. If this
  turns out false in practice, that is a Phase 8 regression, not a Phase 9
  concern.
