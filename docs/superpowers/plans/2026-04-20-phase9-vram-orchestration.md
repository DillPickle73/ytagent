# Phase 9 — VRAM Orchestration Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Make the v2.0 pipeline run end-to-end on a single consumer GPU by (a) reordering stages so all LLM work finishes before any video work starts, (b) explicitly unloading the LM Studio model between the two, and (c) degrading gracefully if the unload command is unavailable.

**Architecture:** One new tool module (`ytagent/tools/vram.py`) that shells out to `lms unload --all`. Two edits to existing files (`state_machine.py` transitions + `orchestrator.py` stages). Two new config fields on `AgentsConfig`. No new dependencies.

**Tech Stack:** Python 3.11, stdlib `subprocess`, Pydantic v2, pytest, loguru. Integrates with LM Studio's bundled `lms` CLI.

**Spec:** `docs/superpowers/specs/2026-04-19-phase9-vram-orchestration-design.md`

---

## File Structure

**Create:**
- `ytagent/tools/vram.py` — `unload_lm_studio_model()` wrapper around `lms unload`.
- `tests/tools/test_vram.py` — unit tests, no GPU required.
- `tests/integration/test_vram_handoff.py` — orchestrator-level integration with mocked unload.
- `.planning/phases/09-vram-orchestration/09-SUMMARY.md` — phase closeout doc with E2E smoke procedure.

**Modify:**
- `ytagent/db/state_machine.py` — repoint `TRANSITIONS` adjacency for new `script → seo → production` order.
- `ytagent/orchestrator.py` — reorder `PIPELINE_STAGES`, update `STAGE_FAIL_MAP`, insert unload call before the `PRODUCED` transition.
- `ytagent/config/models.py` — add two fields to `AgentsConfig`.
- `tests/db/test_state_machine.py` — update `test_valid_full_chain` and `test_rejected_requeues` for new order; add regression tests for new adjacency.
- `tests/test_orchestrator.py` — update any tests that assert the old stage order.

---

## Task 1: State-machine transitions reorder (TDD)

**Files:**
- Modify: `ytagent/db/state_machine.py:20-30`
- Test: `tests/db/test_state_machine.py`

- [ ] **Step 1: Write the failing tests for the new adjacency**

Add to `tests/db/test_state_machine.py`:

```python
def test_scripted_advances_to_seo_done(conn):
    """New order: SCRIPTED → SEO_DONE (was SCRIPTED → PRODUCED)."""
    vid = create_video(conn, "test", "phase9-1")
    advance_state(conn, vid, PipelineState.SCRIPTED)
    advance_state(conn, vid, PipelineState.SEO_DONE)
    row = conn.execute("SELECT state FROM videos WHERE id=?", (vid,)).fetchone()
    assert row["state"] == "SEO_DONE"


def test_seo_done_advances_to_produced(conn):
    """New order: SEO_DONE → PRODUCED (was PRODUCED → SEO_DONE)."""
    vid = create_video(conn, "test", "phase9-2")
    advance_state(conn, vid, PipelineState.SCRIPTED)
    advance_state(conn, vid, PipelineState.SEO_DONE)
    advance_state(conn, vid, PipelineState.PRODUCED)
    row = conn.execute("SELECT state FROM videos WHERE id=?", (vid,)).fetchone()
    assert row["state"] == "PRODUCED"


def test_produced_advances_to_pending_approval(conn):
    """New order: PRODUCED → PENDING_APPROVAL (was SEO_DONE → PENDING_APPROVAL)."""
    vid = create_video(conn, "test", "phase9-3")
    for s in [PipelineState.SCRIPTED, PipelineState.SEO_DONE, PipelineState.PRODUCED]:
        advance_state(conn, vid, s)
    advance_state(conn, vid, PipelineState.PENDING_APPROVAL)
    row = conn.execute("SELECT state FROM videos WHERE id=?", (vid,)).fetchone()
    assert row["state"] == "PENDING_APPROVAL"


def test_scripted_to_produced_is_rejected(conn):
    """Legacy adjacency: SCRIPTED → PRODUCED must now be invalid."""
    vid = create_video(conn, "test", "phase9-4")
    advance_state(conn, vid, PipelineState.SCRIPTED)
    with pytest.raises(ValueError, match="Invalid transition"):
        advance_state(conn, vid, PipelineState.PRODUCED)


def test_failed_production_retries_from_seo_done(conn):
    """Retry edge: FAILED_PRODUCTION → SEO_DONE (was → SCRIPTED)."""
    vid = create_video(conn, "test", "phase9-5")
    for s in [PipelineState.SCRIPTED, PipelineState.SEO_DONE]:
        advance_state(conn, vid, s)
    advance_state(conn, vid, PipelineState.FAILED_PRODUCTION)
    advance_state(conn, vid, PipelineState.SEO_DONE)
    row = conn.execute("SELECT state FROM videos WHERE id=?", (vid,)).fetchone()
    assert row["state"] == "SEO_DONE"


def test_failed_seo_retries_from_scripted(conn):
    """Retry edge: FAILED_SEO → SCRIPTED (was → PRODUCED)."""
    vid = create_video(conn, "test", "phase9-6")
    advance_state(conn, vid, PipelineState.SCRIPTED)
    advance_state(conn, vid, PipelineState.FAILED_SEO)
    advance_state(conn, vid, PipelineState.SCRIPTED)
    row = conn.execute("SELECT state FROM videos WHERE id=?", (vid,)).fetchone()
    assert row["state"] == "SCRIPTED"
```

- [ ] **Step 2: Run the new tests to verify they fail**

Run: `pytest tests/db/test_state_machine.py -v -k "phase9 or scripted_advances or seo_done_advances or produced_advances or scripted_to_produced or failed_production_retries or failed_seo_retries"`
Expected: FAIL with `Invalid transition` on each new-order test and PASS on the legacy-rejection test already (because the forward edge matches current rules) — the mix proves the failures come from the missing new edges.

- [ ] **Step 3: Update TRANSITIONS in `ytagent/db/state_machine.py`**

Replace lines 20-30 with:

```python
TRANSITIONS: dict[PipelineState, list[PipelineState]] = {
    PipelineState.QUEUED:           [PipelineState.SCRIPTED, PipelineState.FAILED_SCRIPT],
    PipelineState.SCRIPTED:         [PipelineState.SEO_DONE, PipelineState.FAILED_SEO],
    PipelineState.SEO_DONE:         [PipelineState.PRODUCED, PipelineState.FAILED_PRODUCTION],
    PipelineState.PRODUCED:         [PipelineState.PENDING_APPROVAL],
    PipelineState.PENDING_APPROVAL: [PipelineState.APPROVED, PipelineState.REJECTED, PipelineState.DISCARDED],
    PipelineState.REJECTED:         [PipelineState.QUEUED, PipelineState.SCRIPTED, PipelineState.SEO_DONE, PipelineState.PRODUCED],
    PipelineState.FAILED_SCRIPT:    [PipelineState.QUEUED],
    PipelineState.FAILED_PRODUCTION:[PipelineState.SEO_DONE],
    PipelineState.FAILED_SEO:       [PipelineState.SCRIPTED],
}
```

(Note: `REJECTED` gains `SEO_DONE` as a valid re-entry point since SEO now runs earlier.)

- [ ] **Step 4: Update the legacy end-to-end tests that assume old order**

Replace `test_valid_full_chain` in `tests/db/test_state_machine.py`:

```python
def test_valid_full_chain(conn):
    vid = create_video(conn, "test", "slug-1")
    for state in [
        PipelineState.SCRIPTED,
        PipelineState.SEO_DONE,
        PipelineState.PRODUCED,
        PipelineState.PENDING_APPROVAL,
    ]:
        advance_state(conn, vid, state)
    row = conn.execute("SELECT state FROM videos WHERE id=?", (vid,)).fetchone()
    assert row["state"] == "PENDING_APPROVAL"
```

Replace `test_rejected_requeues`:

```python
def test_rejected_requeues(conn):
    vid = create_video(conn, "test", "slug-5")
    for s in [
        PipelineState.SCRIPTED,
        PipelineState.SEO_DONE,
        PipelineState.PRODUCED,
        PipelineState.PENDING_APPROVAL,
        PipelineState.REJECTED,
    ]:
        advance_state(conn, vid, s)
    advance_state(conn, vid, PipelineState.QUEUED)
    row = conn.execute("SELECT state FROM videos WHERE id=?", (vid,)).fetchone()
    assert row["state"] == "QUEUED"
```

- [ ] **Step 5: Run the full state-machine suite**

Run: `pytest tests/db/test_state_machine.py -v`
Expected: ALL PASS (new tests + updated legacy tests).

- [ ] **Step 6: Commit**

```bash
git add ytagent/db/state_machine.py tests/db/test_state_machine.py
git commit -m "refactor(09): reorder state machine to script→seo→production

New adjacency satisfies VRAM-01 (all LLM work before video). Retry edges
repointed: FAILED_PRODUCTION→SEO_DONE, FAILED_SEO→SCRIPTED. REJECTED gains
SEO_DONE as a valid re-entry point."
```

---

## Task 2: Orchestrator stage reorder (TDD)

**Files:**
- Modify: `ytagent/orchestrator.py:15-27`
- Test: `tests/test_orchestrator.py` (extend)

- [ ] **Step 1: Write a failing test that asserts the new stage order**

Add to `tests/test_orchestrator.py`:

```python
def test_pipeline_stages_run_seo_before_production():
    """VRAM-01: all LLM agents must run before production."""
    from ytagent.orchestrator import PIPELINE_STAGES
    stage_order = [agent for _, _, agent in PIPELINE_STAGES if agent]
    script_idx = stage_order.index("script")
    seo_idx = stage_order.index("seo_thumbnail")
    prod_idx = stage_order.index("production")
    assert script_idx < seo_idx < prod_idx, (
        f"Expected script < seo_thumbnail < production; got {stage_order}"
    )


def test_stage_fail_map_covers_new_order():
    """Every non-terminal stage must map to a FAILED_* target."""
    from ytagent.orchestrator import PIPELINE_STAGES, STAGE_FAIL_MAP
    from ytagent.db.state_machine import PipelineState
    for from_state, _, agent in PIPELINE_STAGES:
        if agent is None:
            continue  # auto-advance stages do not need a fail target
        assert from_state in STAGE_FAIL_MAP, (
            f"{from_state} has agent '{agent}' but no STAGE_FAIL_MAP entry"
        )
```

- [ ] **Step 2: Run to verify failure**

Run: `pytest tests/test_orchestrator.py::test_pipeline_stages_run_seo_before_production tests/test_orchestrator.py::test_stage_fail_map_covers_new_order -v`
Expected: FAIL — current order is `script → production → seo_thumbnail`.

- [ ] **Step 3: Update `PIPELINE_STAGES` and `STAGE_FAIL_MAP` in `ytagent/orchestrator.py`**

Replace lines 15-27 with:

```python
# Maps each state to the next success state and the agent that handles it.
# None as agent_name means auto-advance (no agent work required).
# Order satisfies VRAM-01: all LLM stages (script, seo_thumbnail) complete
# before the GPU-heavy production stage begins.
PIPELINE_STAGES = [
    (PipelineState.QUEUED,      PipelineState.SCRIPTED,          "script"),
    (PipelineState.SCRIPTED,    PipelineState.SEO_DONE,          "seo_thumbnail"),
    (PipelineState.SEO_DONE,    PipelineState.PRODUCED,          "production"),
    (PipelineState.PRODUCED,    PipelineState.PENDING_APPROVAL,  None),   # auto-advance
]

# Maps each from-state to its corresponding FAILED_* state for error handling
STAGE_FAIL_MAP = {
    PipelineState.QUEUED:      PipelineState.FAILED_SCRIPT,
    PipelineState.SCRIPTED:    PipelineState.FAILED_SEO,
    PipelineState.SEO_DONE:    PipelineState.FAILED_PRODUCTION,
}
```

- [ ] **Step 4: Run orchestrator tests**

Run: `pytest tests/test_orchestrator.py -v`
Expected: the two new tests pass. If any pre-existing test fails because it encoded the old order, update it to match the new order (keep test intent identical; just swap the stage labels).

- [ ] **Step 5: Run the full suite to catch anything else**

Run: `pytest -x`
Expected: ALL PASS. Any production-related fixture that stages a video at `SCRIPTED` expecting to run production directly must now stage at `SEO_DONE` — update those fixtures in place.

- [ ] **Step 6: Commit**

```bash
git add ytagent/orchestrator.py tests/test_orchestrator.py
git commit -m "refactor(09): reorder PIPELINE_STAGES to match state machine

script → seo_thumbnail → production. STAGE_FAIL_MAP updated so SEO_DONE
now routes to FAILED_PRODUCTION."
```

---

## Task 3: Config — LM Studio unload settings

**Files:**
- Modify: `ytagent/config/models.py:10-13`
- Modify: `config.yaml` (if it contains an `agents:` block)
- Test: `tests/config/` (extend or add)

- [ ] **Step 1: Write a failing test for the new fields**

Add to `tests/config/test_models.py` (create if missing):

```python
from ytagent.config.models import AgentsConfig


def test_agents_config_has_unload_defaults():
    c = AgentsConfig()
    assert c.lm_studio_unload_enabled is True
    assert c.lm_studio_unload_timeout_s == 10.0


def test_agents_config_accepts_unload_overrides():
    c = AgentsConfig(lm_studio_unload_enabled=False, lm_studio_unload_timeout_s=5.5)
    assert c.lm_studio_unload_enabled is False
    assert c.lm_studio_unload_timeout_s == 5.5
```

- [ ] **Step 2: Run to verify failure**

Run: `pytest tests/config/test_models.py -v`
Expected: FAIL with `ValidationError` on unknown fields OR `AttributeError`.

- [ ] **Step 3: Add the fields in `ytagent/config/models.py`**

Replace the `AgentsConfig` class at lines 10-13 with:

```python
class AgentsConfig(BaseModel):
    lm_studio_url: str = "http://localhost:1234/v1"
    lm_studio_model: str = "gemma-4"
    max_tokens: int = 4096
    # Phase 9 (VRAM-02/03): unload LM Studio model before video generation.
    # Disabled only for tests that do not want to touch the `lms` CLI and for
    # users running LM Studio on a separate machine.
    lm_studio_unload_enabled: bool = True
    lm_studio_unload_timeout_s: float = 10.0
```

- [ ] **Step 4: Run the config tests**

Run: `pytest tests/config/ -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add ytagent/config/models.py tests/config/test_models.py
git commit -m "feat(09): add LM Studio unload config fields to AgentsConfig

lm_studio_unload_enabled (default True) and lm_studio_unload_timeout_s
(default 10.0s) control the Phase 9 VRAM handoff."
```

---

## Task 4: VRAM tool — `unload_lm_studio_model()` (TDD)

**Files:**
- Create: `ytagent/tools/vram.py`
- Test: `tests/tools/test_vram.py`

- [ ] **Step 1: Write the failing tests first**

Create `tests/tools/test_vram.py`:

```python
"""Unit tests for ytagent/tools/vram.py — LM Studio unload wrapper."""
import subprocess
from unittest.mock import patch, MagicMock

import pytest

from ytagent.tools.vram import unload_lm_studio_model


def test_disabled_returns_true_without_subprocess():
    """enabled=False skips subprocess entirely and reports success."""
    with patch("ytagent.tools.vram.subprocess.run") as mock_run:
        assert unload_lm_studio_model(enabled=False, timeout_s=10.0) is True
        mock_run.assert_not_called()


def test_success_returns_true():
    """A clean exit from `lms unload --all` returns True."""
    fake = MagicMock(returncode=0, stdout="Unloaded 1 model", stderr="")
    with patch("ytagent.tools.vram.subprocess.run", return_value=fake) as mock_run:
        assert unload_lm_studio_model(enabled=True, timeout_s=10.0) is True
        args, kwargs = mock_run.call_args
        assert args[0][0] == "lms"
        assert "unload" in args[0]
        assert kwargs["timeout"] == 10.0
        assert kwargs["check"] is False


def test_missing_lms_returns_false():
    """FileNotFoundError (lms not on PATH) is caught and returns False."""
    with patch(
        "ytagent.tools.vram.subprocess.run",
        side_effect=FileNotFoundError("[WinError 2] cannot find lms"),
    ):
        assert unload_lm_studio_model(enabled=True, timeout_s=10.0) is False


def test_timeout_returns_false():
    """subprocess.TimeoutExpired is caught and returns False."""
    with patch(
        "ytagent.tools.vram.subprocess.run",
        side_effect=subprocess.TimeoutExpired(cmd=["lms"], timeout=1.0),
    ):
        assert unload_lm_studio_model(enabled=True, timeout_s=1.0) is False


def test_nonzero_exit_returns_false():
    """Nonzero return code reports failure without raising."""
    fake = MagicMock(returncode=1, stdout="", stderr="no model loaded")
    with patch("ytagent.tools.vram.subprocess.run", return_value=fake):
        assert unload_lm_studio_model(enabled=True, timeout_s=10.0) is False


def test_specific_model_passed_when_provided():
    """When `model` is supplied, `lms unload <model>` is called."""
    fake = MagicMock(returncode=0, stdout="", stderr="")
    with patch("ytagent.tools.vram.subprocess.run", return_value=fake) as mock_run:
        unload_lm_studio_model(enabled=True, timeout_s=10.0, model="gemma-4")
        args, _ = mock_run.call_args
        assert args[0] == ["lms", "unload", "gemma-4"]


def test_no_model_uses_unload_all():
    """When `model` is None, `lms unload --all` is called."""
    fake = MagicMock(returncode=0, stdout="", stderr="")
    with patch("ytagent.tools.vram.subprocess.run", return_value=fake) as mock_run:
        unload_lm_studio_model(enabled=True, timeout_s=10.0, model=None)
        args, _ = mock_run.call_args
        assert args[0] == ["lms", "unload", "--all"]
```

- [ ] **Step 2: Run to verify failure**

Run: `pytest tests/tools/test_vram.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'ytagent.tools.vram'`.

- [ ] **Step 3: Implement `ytagent/tools/vram.py`**

Create the file with this exact content:

```python
"""VRAM handoff helpers (Phase 9 / VRAM-02, VRAM-03).

Shells out to LM Studio's bundled `lms` CLI to evict the currently-loaded
model from GPU VRAM before ProductionAgent starts wan2gp. Failures are
swallowed and reported as a bool so the orchestrator can warn and continue
(VRAM-03).
"""
from __future__ import annotations

import subprocess

from loguru import logger


def unload_lm_studio_model(
    enabled: bool,
    timeout_s: float,
    model: str | None = None,
) -> bool:
    """Evict the LM Studio model via `lms unload`.

    Returns True on success (including when disabled). Returns False on any
    failure path — `lms` missing, nonzero exit, timeout, unexpected OSError.
    Never raises.
    """
    if not enabled:
        logger.info("[vram] LM Studio unload disabled by config; skipping")
        return True

    cmd = ["lms", "unload", model] if model else ["lms", "unload", "--all"]
    try:
        result = subprocess.run(
            cmd,
            timeout=timeout_s,
            check=False,
            capture_output=True,
            text=True,
        )
    except FileNotFoundError:
        logger.warning(
            "[vram] `lms` CLI not on PATH; skipping unload. Install LM Studio "
            "or set lm_studio_unload_enabled=false to silence this warning."
        )
        return False
    except subprocess.TimeoutExpired:
        logger.warning(f"[vram] `lms unload` timed out after {timeout_s}s")
        return False
    except OSError as e:
        logger.warning(f"[vram] `lms unload` raised unexpected OSError: {e}")
        return False

    if result.returncode == 0:
        logger.info(f"[vram] LM Studio unload ok: {result.stdout.strip()}")
        return True

    tail = (result.stderr or result.stdout or "").strip()
    logger.warning(
        f"[vram] `lms unload` exit={result.returncode}; continuing. stderr: {tail}"
    )
    return False
```

- [ ] **Step 4: Run the VRAM unit tests**

Run: `pytest tests/tools/test_vram.py -v`
Expected: ALL PASS.

- [ ] **Step 5: Commit**

```bash
git add ytagent/tools/vram.py tests/tools/test_vram.py
git commit -m "feat(09): add unload_lm_studio_model() VRAM handoff helper

Shells out to \`lms unload --all\` (or \`lms unload <model>\`) and swallows all
failure modes — FileNotFoundError, TimeoutExpired, nonzero exit, generic OSError
— returning a bool so the orchestrator can warn and continue."
```

---

## Task 5: Orchestrator VRAM handoff wiring (TDD)

**Files:**
- Modify: `ytagent/orchestrator.py` (imports + `process_video` body)
- Test: `tests/integration/test_vram_handoff.py`

- [ ] **Step 1: Write the failing integration tests**

Create `tests/integration/test_vram_handoff.py`:

```python
"""Integration tests for Phase 9 VRAM handoff — orchestrator + unload stub."""
from unittest.mock import patch, MagicMock

import pytest

from ytagent.config.models import AppConfig
from ytagent.db.state_machine import PipelineState, advance_state, create_video
from ytagent.orchestrator import Orchestrator


@pytest.fixture
def staged_video(conn):
    """Return (orchestrator, video_id) with the video already at SEO_DONE."""
    vid = create_video(conn, "test-channel", "phase9-handoff")
    advance_state(conn, vid, PipelineState.SCRIPTED)
    advance_state(conn, vid, PipelineState.SEO_DONE)
    return Orchestrator(conn=conn, config=AppConfig()), vid


def test_unload_called_once_before_production(staged_video, monkeypatch):
    orch, vid = staged_video
    calls: list[dict] = []

    def fake_unload(*, enabled, timeout_s, model=None):
        calls.append({"enabled": enabled, "timeout_s": timeout_s, "model": model})
        return True

    monkeypatch.setattr(
        "ytagent.orchestrator.unload_lm_studio_model", fake_unload
    )
    # Stub production so we exercise wiring without touching GPU/filesystem.
    with patch("ytagent.orchestrator.ProductionAgent") as MockProd:
        MockProd.return_value.produce = MagicMock(return_value=None)
        orch.process_video(vid)

    assert len(calls) == 1
    assert calls[0]["enabled"] is True
    assert calls[0]["model"] == AppConfig().agents.lm_studio_model
    # production must have been called after the unload.
    MockProd.assert_called_once()


def test_unload_failure_does_not_stop_pipeline(staged_video, monkeypatch):
    """VRAM-03: if unload returns False, pipeline still proceeds."""
    orch, vid = staged_video
    monkeypatch.setattr(
        "ytagent.orchestrator.unload_lm_studio_model",
        lambda **kw: False,
    )
    with patch("ytagent.orchestrator.ProductionAgent") as MockProd:
        MockProd.return_value.produce = MagicMock(return_value=None)
        final = orch.process_video(vid)

    # Should reach PENDING_APPROVAL despite unload failure
    assert final == PipelineState.PENDING_APPROVAL
    MockProd.assert_called_once()


def test_unload_skipped_when_not_at_production_boundary(conn, monkeypatch):
    """Unload must NOT fire for the script or seo stages."""
    vid = create_video(conn, "test-channel", "phase9-noboundary")
    calls: list = []
    monkeypatch.setattr(
        "ytagent.orchestrator.unload_lm_studio_model",
        lambda **kw: calls.append(kw) or True,
    )
    orch = Orchestrator(conn=conn, config=AppConfig())
    # Stub both LLM agents; the video starts at QUEUED so script runs first.
    with patch("ytagent.orchestrator.ScriptAgent") as MockScript, \
         patch("ytagent.orchestrator.SeoThumbnailAgent") as MockSeo, \
         patch("ytagent.orchestrator.ProductionAgent") as MockProd:
        MockScript.return_value.generate = MagicMock()
        MockSeo.return_value.generate_metadata = MagicMock()
        MockProd.return_value.produce = MagicMock()
        orch.process_video(vid)

    # Exactly one unload call — at the SEO_DONE → PRODUCED boundary.
    assert len(calls) == 1
```

- [ ] **Step 2: Run to verify failure**

Run: `pytest tests/integration/test_vram_handoff.py -v`
Expected: FAIL with `AttributeError` (no `unload_lm_studio_model` attribute on orchestrator module) or the calls list staying empty.

- [ ] **Step 3: Wire the handoff into `ytagent/orchestrator.py`**

Add an import near the other imports:

```python
from ytagent.tools.vram import unload_lm_studio_model
```

Inside `process_video`, after the `if agent_name:` branch is selected but before the agent runs, insert the handoff at the production boundary. Replace the existing `if agent_name == "production":` branch so the full block looks like:

```python
if agent_name:
    ch = self.conn.execute(
        "SELECT channel_id FROM videos WHERE id=?", (video_id,)
    ).fetchone()["channel_id"]
    if agent_name == "script":
        agent = ScriptAgent(conn=self.conn, config=self.config, channel_id=ch)
        agent.generate(video_id=video_id)
    elif agent_name == "seo_thumbnail":
        agent = SeoThumbnailAgent(conn=self.conn, config=self.config, channel_id=ch)
        agent.generate_metadata(video_id=video_id)
    elif agent_name == "production":
        # VRAM-02/03: evict LM Studio model before wan2gp subprocess starts.
        # Failure is logged inside unload_lm_studio_model; we never block on it.
        unload_ok = unload_lm_studio_model(
            enabled=self.config.agents.lm_studio_unload_enabled,
            timeout_s=self.config.agents.lm_studio_unload_timeout_s,
            model=self.config.agents.lm_studio_model,
        )
        logger.info(
            f"[orchestrator] VRAM handoff: unload_ok={unload_ok}; "
            f"starting production for video {video_id}"
        )
        agent = ProductionAgent(conn=self.conn, config=self.config, channel_id=ch)
        agent.produce(video_id=video_id)
    else:
        logger.info(
            f"[orchestrator] Agent '{agent_name}' would run here (stub)"
        )
```

- [ ] **Step 4: Run the integration tests**

Run: `pytest tests/integration/test_vram_handoff.py -v`
Expected: ALL PASS.

- [ ] **Step 5: Run the full suite**

Run: `pytest -x`
Expected: ALL PASS. If a prior orchestrator test patches `ProductionAgent` and does not patch `unload_lm_studio_model`, add the patch so the test runs without invoking `lms`.

- [ ] **Step 6: Commit**

```bash
git add ytagent/orchestrator.py tests/integration/test_vram_handoff.py
git commit -m "feat(09): wire VRAM handoff into orchestrator at SEO_DONE→PRODUCED

Before ProductionAgent starts, call unload_lm_studio_model() and log
unload_ok. Pipeline proceeds regardless (VRAM-03)."
```

---

## Task 6: Phase 9 SUMMARY + E2E smoke procedure

**Files:**
- Create: `.planning/phases/09-vram-orchestration/09-SUMMARY.md`

- [ ] **Step 1: Write the SUMMARY**

Create `.planning/phases/09-vram-orchestration/09-SUMMARY.md`:

```markdown
# Phase 9 — VRAM Orchestration & Integration

**Status:** Complete
**Requirements:** VRAM-01, VRAM-02, VRAM-03

## What shipped

1. **Pipeline reorder** (`ytagent/db/state_machine.py`, `ytagent/orchestrator.py`):
   new adjacency is `QUEUED → SCRIPTED → SEO_DONE → PRODUCED → PENDING_APPROVAL`.
   Retry edges: `FAILED_PRODUCTION → SEO_DONE`, `FAILED_SEO → SCRIPTED`.

2. **`ytagent/tools/vram.py`**: `unload_lm_studio_model(enabled, timeout_s, model=None)`
   shells out to `lms unload` and swallows all failure modes.

3. **Orchestrator wiring**: at the `SEO_DONE → PRODUCED` boundary, the
   orchestrator calls the unload and logs `VRAM handoff: unload_ok={bool}`.
   Pipeline proceeds whether unload succeeded or not.

4. **Config**: `AgentsConfig.lm_studio_unload_enabled` (default True) and
   `lm_studio_unload_timeout_s` (default 10.0s).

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
Repeat step 2 with `lms` removed from PATH (`PATH=<rest-of-path> python -m ytagent run ...`). Expected:
- `[vram] \`lms\` CLI not on PATH; skipping unload` warning
- `VRAM handoff: unload_ok=False` log line
- Pipeline still reaches `PENDING_APPROVAL` (video may OOM if VRAM is tight, but the pipeline itself does not crash on the handoff).

## Known limitations

- `lms unload --all` evicts every loaded model; users who keep multiple
  models resident in LM Studio for reasons unrelated to YTAgent will want
  `lm_studio_unload_enabled=False` and a manual unload workflow.
- Next LLM call after unload re-loads Gemma 4 — ~30s cost once per pipeline
  cycle. Acceptable vs. the OOM alternative.
```

- [ ] **Step 2: Update ROADMAP progress table**

Edit `.planning/ROADMAP.md`:

- Flip the Phase 9 checkbox on line 28 from `[ ]` to `[x]` and append `-- completed 2026-04-20`.
- In the Progress table (line 88), change `| 9. VRAM Orchestration & Integration | v2.0 | 0/TBD | Not started | - |` to `| 9. VRAM Orchestration & Integration | v2.0 | 6/6 | Complete | 2026-04-20 |` (6 matches the six tasks in this plan).

- [ ] **Step 3: Commit**

```bash
git add .planning/phases/09-vram-orchestration/09-SUMMARY.md .planning/ROADMAP.md
git commit -m "docs(09): close out Phase 9 — VRAM orchestration complete

All three VRAM requirements satisfied: pipeline reorder (VRAM-01), lms
unload handoff (VRAM-02), graceful degradation on unload failure (VRAM-03).
E2E smoke procedure documented."
```

---

## Post-plan validation

After Task 6 commits:

- [ ] Run `pytest -x` one last time. All tests pass.
- [ ] If LM Studio + wan2gp are available locally, run the E2E smoke procedure from the SUMMARY and confirm:
  - No CUDA OOM
  - `VRAM handoff: unload_ok=True` appears between SEO and production
  - Final state `PENDING_APPROVAL`

If either check fails, do **not** mark Phase 9 complete in the ROADMAP — open an entry under `.planning/phases/999.x-*` describing the symptom and roll back the ROADMAP edit.

---

## Self-review notes

- **Spec coverage:** VRAM-01 (Task 1 + 2 reorder), VRAM-02 (Task 4 unload tool + Task 5 wiring), VRAM-03 (Task 4 swallows failures, Task 5 never blocks on result), config surface (Task 3), tests + E2E procedure (Task 6).
- **Type consistency:** `unload_lm_studio_model(enabled, timeout_s, model=None)` signature identical in tests (Task 4) and caller (Task 5). Config fields match across Tasks 3 and 5.
- **No placeholders.** Every step has exact code or an exact command.
