# Week 1 — Observability Foundation Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Instrument the YTAgent pipeline with Phoenix LLM tracing, add two SQLite columns (`state_transitions.prompt_version`, `videos.verified_at`), and ship a baseline performance bench harness — so every later improvement (Week 2 llama-server migration, Week 5 evals, Week 6 custom spans) can be measured against a hard number instead of guessed at.

**Architecture:** A new `ytagent/telemetry.py` module owns all observability bootstrap; called once from `__main__` after startup checks, gated by `YTAGENT_PHOENIX=1`. Patches the OpenAI SDK at the class level via `OpenAIInstrumentor` so every `chat.completions.create` call (BaseAgent, ScriptAgent direct, SeoThumbnailAgent direct) emits OpenTelemetry spans. Schema migrations use idempotent `ALTER TABLE … OperationalError`-swallow pattern. `prompt_version` is a class attribute on each agent (`"v1"`, manually bumped) and threaded through `advance_state()` on **both** success and failure transitions. A `scripts/bench.py` runs the orchestrator N times and writes per-stage durations, token counts, and tok/s to `data/bench/bench-<ISO>.json` for Week 2 comparison.

**Tech Stack:** Python 3.11, OpenAI SDK (against LM Studio), arize-phoenix (in-process Phoenix), openinference-instrumentation-openai, sqlite3 (stdlib), loguru, pytest, rich.

**Spec:** `docs/superpowers/specs/2026-04-30-week1-observability-design.md`

---

## File Structure

### NEW
- `ytagent/telemetry.py` — `init_tracing(enabled)`. Single responsibility: boot Phoenix and patch OpenAI SDK; never raise.
- `scripts/__init__.py` — empty; promotes `scripts/` to a package so tests can `from scripts import bench`.
- `scripts/bench.py` — CLI bench harness; runs orchestrator N times, computes per-stage durations + tok/s, writes JSON.
- `tests/test_telemetry.py` — three cases: disabled, enabled-success (mocked deps), enabled-failure-swallowed.
- `tests/test_bench.py` — covers the pure helpers (`_aggregate`, `_read_costs`) and the YTAGENT_MOCK guard.

### MODIFIED
- `ytagent/__main__.py` — call `init_tracing()` after `run_startup_checks()`.
- `ytagent/db/schema.py` — append two `ALTER TABLE` migrations to `init_db()`.
- `ytagent/db/state_machine.py` — extend `advance_state()` signature with `prompt_version: str | None = None`; persist into `state_transitions`.
- `ytagent/orchestrator.py` — capture `prompt_version` from the agent class for the current stage; thread it into all three `advance_state()` call sites (1 success + 2 failure).
- `ytagent/agents/script.py` — class attr `prompt_version = "v1"`.
- `ytagent/agents/seo_thumbnail.py` — class attr `prompt_version = "v1"`.
- `ytagent/agents/research.py` — class attr `prompt_version = "v1"` (trace-tag only; research has no FSM transition).
- `ytagent/agents/production.py` — class attr `prompt_version: str | None = None` (no LLM).
- `tests/db/test_schema.py` — assert both new columns exist; assert `init_db()` is idempotent.
- `tests/db/test_state_machine.py` — assert `prompt_version` round-trips; default is NULL.
- `tests/test_orchestrator.py` — assert `prompt_version` recorded on the success transition AND on `FAILED_SCRIPT` after a forced exception.
- `requirements.txt` — add `arize-phoenix` and `openinference-instrumentation-openai`.

---

## Task 1: Add observability dependencies

**Files:**
- Modify: `requirements.txt`

- [ ] **Step 1: Append the two new deps**

Add at the bottom of `requirements.txt`:

```
# Observability (Week 1)
arize-phoenix>=4.0.0
openinference-instrumentation-openai>=0.1.0
```

- [ ] **Step 2: Install them**

Run: `pip install arize-phoenix openinference-instrumentation-openai`
Expected: both packages install without error. (If pip pulls a large transitive set, that's expected — Phoenix bundles its own UI.)

- [ ] **Step 3: Commit**

```bash
git add requirements.txt
git commit -m "chore: add arize-phoenix + openinference deps for Week 1 tracing"
```

---

## Task 2: Telemetry module (TDD)

**Files:**
- Create: `ytagent/telemetry.py`
- Test: `tests/test_telemetry.py`

- [ ] **Step 1: Write failing tests**

Create `tests/test_telemetry.py`:

```python
"""Tests for ytagent/telemetry.py — Phoenix bootstrap, never blocks pipeline."""
import sys
from unittest.mock import MagicMock


def test_init_tracing_disabled_returns_false():
    from ytagent.telemetry import init_tracing
    assert init_tracing(enabled=False) is False


def test_init_tracing_enabled_with_mocked_deps(monkeypatch):
    """Enabled + deps available: launches Phoenix and instruments OpenAI SDK."""
    fake_phoenix = MagicMock()
    fake_instrumentor = MagicMock()
    fake_oi = MagicMock(OpenAIInstrumentor=MagicMock(return_value=fake_instrumentor))

    monkeypatch.setitem(sys.modules, "phoenix", fake_phoenix)
    monkeypatch.setitem(sys.modules, "openinference.instrumentation.openai", fake_oi)

    from ytagent.telemetry import init_tracing
    assert init_tracing(enabled=True) is True
    fake_phoenix.launch_app.assert_called_once()
    fake_instrumentor.instrument.assert_called_once()


def test_init_tracing_swallows_failure(monkeypatch):
    """If Phoenix boot raises (e.g. port in use), return False; do not propagate."""
    fake_phoenix = MagicMock()
    fake_phoenix.launch_app.side_effect = RuntimeError("port 6006 in use")
    fake_oi = MagicMock()
    monkeypatch.setitem(sys.modules, "phoenix", fake_phoenix)
    monkeypatch.setitem(sys.modules, "openinference.instrumentation.openai", fake_oi)

    from ytagent.telemetry import init_tracing
    assert init_tracing(enabled=True) is False
```

- [ ] **Step 2: Run tests — verify they fail**

Run: `pytest tests/test_telemetry.py -v`
Expected: 3 tests, all FAIL with `ModuleNotFoundError: No module named 'ytagent.telemetry'`.

- [ ] **Step 3: Implement `ytagent/telemetry.py`**

Create the file with exactly this content:

```python
"""Phoenix tracing bootstrap.

Single entry point: init_tracing(enabled).

When enabled, launches the local Phoenix UI on :6006 and instruments the OpenAI
SDK so every chat.completions.create call emits an OpenTelemetry span. Boot
failures (port-in-use, missing package, etc.) are caught and logged; the
function returns False and the pipeline continues without traces. Observability
must never block production work.
"""
from loguru import logger


def init_tracing(enabled: bool = False) -> bool:
    """Boot Phoenix and patch the OpenAI SDK if enabled.

    Returns True if instrumentation activated, False otherwise. Failure is
    non-fatal.
    """
    if not enabled:
        return False
    try:
        import phoenix as px
        from openinference.instrumentation.openai import OpenAIInstrumentor

        px.launch_app()
        OpenAIInstrumentor().instrument()
        logger.info("[telemetry] Phoenix at http://localhost:6006")
        return True
    except Exception as e:
        logger.warning(
            f"[telemetry] Phoenix init failed; continuing without traces: {e}"
        )
        return False
```

- [ ] **Step 4: Run tests — verify they pass**

Run: `pytest tests/test_telemetry.py -v`
Expected: 3 PASS.

- [ ] **Step 5: Commit**

```bash
git add ytagent/telemetry.py tests/test_telemetry.py
git commit -m "feat(telemetry): add init_tracing() Phoenix bootstrap (non-fatal)"
```

---

## Task 3: Wire telemetry into `__main__`

**Files:**
- Modify: `ytagent/__main__.py`

This is trivial 3-line wiring. We rely on Task 2's tests for `init_tracing` semantics and the smoke test in Task 9 for end-to-end verification.

- [ ] **Step 1: Add `os` import**

In `ytagent/__main__.py`, change the top-of-file imports from:

```python
import sys
import shutil

from rich.table import Table
from rich.console import Console

from ytagent.config.loader import load_config
from ytagent.tools.filesystem import ensure_channel_dirs
```

to:

```python
import os
import sys
import shutil

from rich.table import Table
from rich.console import Console

from ytagent.config.loader import load_config
from ytagent.telemetry import init_tracing
from ytagent.tools.filesystem import ensure_channel_dirs
```

- [ ] **Step 2: Call `init_tracing()` in `main()`**

In `ytagent/__main__.py:main()`, change:

```python
def main():
    run_startup_checks()
    config = load_config()
```

to:

```python
def main():
    run_startup_checks()
    init_tracing(enabled=os.getenv("YTAGENT_PHOENIX") == "1")
    config = load_config()
```

- [ ] **Step 3: Sanity check — module still imports and passes existing tests**

Run: `pytest tests/test_startup.py -v`
Expected: existing tests still PASS (no behavioral change for the unset-env case).

- [ ] **Step 4: Commit**

```bash
git add ytagent/__main__.py
git commit -m "feat(telemetry): wire init_tracing into main, gated by YTAGENT_PHOENIX=1"
```

---

## Task 4: Schema migrations (TDD)

**Files:**
- Modify: `ytagent/db/schema.py`
- Test: `tests/db/test_schema.py`

- [ ] **Step 1: Write failing tests**

Append to `tests/db/test_schema.py`:

```python
def test_state_transitions_has_prompt_version(conn):
    cols = [r[1] for r in conn.execute(
        "PRAGMA table_info(state_transitions)"
    ).fetchall()]
    assert "prompt_version" in cols


def test_videos_has_verified_at(conn):
    cols = [r[1] for r in conn.execute(
        "PRAGMA table_info(videos)"
    ).fetchall()]
    assert "verified_at" in cols


def test_init_db_idempotent_on_already_migrated(tmp_path):
    """Running init_db() twice on the same file must not raise (no SQLite
    'duplicate column' error). The columns should still be present after the
    second call."""
    db_file = str(tmp_path / "idem.db")
    c1 = init_db(db_file)
    c1.close()
    c2 = init_db(db_file)  # must not raise
    cols_st = [r[1] for r in c2.execute(
        "PRAGMA table_info(state_transitions)"
    ).fetchall()]
    cols_v = [r[1] for r in c2.execute(
        "PRAGMA table_info(videos)"
    ).fetchall()]
    c2.close()
    assert "prompt_version" in cols_st
    assert "verified_at" in cols_v
```

- [ ] **Step 2: Run tests — verify they fail**

Run: `pytest tests/db/test_schema.py -v`
Expected: 3 new tests FAIL (`AssertionError: 'prompt_version' not in [...]` and similar).

- [ ] **Step 3: Add migrations to `init_db()`**

In `ytagent/db/schema.py`, change `init_db()` to insert the two `ALTER TABLE` blocks before `conn.commit()`:

```python
def init_db(db_path: str = "data/ytagent.db") -> sqlite3.Connection:
    """Initialize SQLite database with all tables and WAL mode enabled.

    Idempotent: running against an already-initialized DB is a no-op. Schema
    additions use ALTER TABLE wrapped in OperationalError-swallow because
    SQLite has no ADD COLUMN IF NOT EXISTS.
    """
    if db_path != ":memory:":
        Path(db_path).parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db_path, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    for stmt in [
        CREATE_VIDEOS,
        CREATE_STATE_TRANSITIONS,
        CREATE_STRUCTURE_LOG,
        CREATE_METRICS,
        CREATE_TOPIC_HISTORY,
        CREATE_QUOTA_USAGE,
        CREATE_VISUAL_LOG,
        CREATE_VIDEO_RATINGS,
        CREATE_REJECTION_FEEDBACK,
    ]:
        conn.execute(stmt)

    # Week 1 observability migrations. SQLite has no ADD COLUMN IF NOT EXISTS;
    # the OperationalError swallow is the canonical idempotency pattern.
    try:
        conn.execute("ALTER TABLE state_transitions ADD COLUMN prompt_version TEXT")
    except sqlite3.OperationalError:
        pass
    try:
        conn.execute("ALTER TABLE videos ADD COLUMN verified_at TEXT")
    except sqlite3.OperationalError:
        pass

    conn.commit()
    return conn
```

- [ ] **Step 4: Run tests — verify they pass**

Run: `pytest tests/db/test_schema.py -v`
Expected: all schema tests PASS, including the existing 3 and the 3 new ones.

- [ ] **Step 5: Run the broader DB suite to verify nothing regressed**

Run: `pytest tests/db/ -v`
Expected: all PASS.

- [ ] **Step 6: Commit**

```bash
git add ytagent/db/schema.py tests/db/test_schema.py
git commit -m "feat(db): add prompt_version + verified_at columns (idempotent ALTER)"
```

---

## Task 5: Extend `advance_state()` with `prompt_version` (TDD)

**Files:**
- Modify: `ytagent/db/state_machine.py`
- Test: `tests/db/test_state_machine.py`

- [ ] **Step 1: Write failing tests**

Append to `tests/db/test_state_machine.py`:

```python
def test_advance_state_writes_prompt_version(conn):
    vid = create_video(conn, "test", "pv-1")
    advance_state(conn, vid, PipelineState.SCRIPTED, prompt_version="v1")
    row = conn.execute(
        "SELECT prompt_version FROM state_transitions WHERE video_id=?",
        (vid,),
    ).fetchone()
    assert row["prompt_version"] == "v1"


def test_advance_state_default_prompt_version_is_null(conn):
    """Backward compat: existing call sites that don't pass prompt_version
    must still work and store NULL."""
    vid = create_video(conn, "test", "pv-2")
    advance_state(conn, vid, PipelineState.SCRIPTED)  # no kwarg
    row = conn.execute(
        "SELECT prompt_version FROM state_transitions WHERE video_id=?",
        (vid,),
    ).fetchone()
    assert row["prompt_version"] is None


def test_advance_state_prompt_version_on_failure_path(conn):
    """prompt_version threads through FAILED_* transitions too — needed
    because diagnostic value is highest when a stage fails."""
    vid = create_video(conn, "test", "pv-3")
    advance_state(conn, vid, PipelineState.FAILED_SCRIPT,
                  error="boom", prompt_version="v2")
    row = conn.execute(
        "SELECT prompt_version, error FROM state_transitions WHERE video_id=?",
        (vid,),
    ).fetchone()
    assert row["prompt_version"] == "v2"
    assert row["error"] == "boom"
```

- [ ] **Step 2: Run tests — verify they fail**

Run: `pytest tests/db/test_state_machine.py -v`
Expected: 3 new tests FAIL with `TypeError: advance_state() got an unexpected keyword argument 'prompt_version'`.

- [ ] **Step 3: Update `advance_state()` signature and INSERT**

In `ytagent/db/state_machine.py`, replace the entire `advance_state()` function with:

```python
def advance_state(
    conn: sqlite3.Connection,
    video_id: int,
    to_state: PipelineState,
    error: str | None = None,
    prompt_version: str | None = None,
) -> None:
    """Transition a video to a new state, enforcing valid transitions.

    Raises ValueError if the video is not found or the transition is invalid.
    Increments retry_count when transitioning into a FAILED_* state.
    Logs every transition to the state_transitions audit table, recording the
    optional prompt_version so we can correlate quality regressions with
    specific prompt revisions.
    """
    row = conn.execute(
        "SELECT state, channel_id FROM videos WHERE id = ?", (video_id,)
    ).fetchone()
    if row is None:
        raise ValueError(f"Video {video_id} not found")

    from_state = PipelineState(row["state"])
    channel_id = row["channel_id"]

    allowed = TRANSITIONS.get(from_state, [])
    if to_state not in allowed:
        raise ValueError(
            f"Invalid transition {from_state} -> {to_state}. "
            f"Allowed: {[s.value for s in allowed]}"
        )

    now = datetime.utcnow().isoformat()

    conn.execute(
        "UPDATE videos SET state=?, updated_at=?, error=? WHERE id=?",
        (to_state.value, now, error, video_id),
    )

    if to_state in FAILED_STATES:
        conn.execute(
            "UPDATE videos SET retry_count = retry_count + 1 WHERE id=?",
            (video_id,),
        )

    conn.execute(
        "INSERT INTO state_transitions "
        "(video_id, channel_id, from_state, to_state, error, ts, prompt_version) "
        "VALUES (?, ?, ?, ?, ?, ?, ?)",
        (
            video_id,
            channel_id,
            from_state.value,
            to_state.value,
            error,
            now,
            prompt_version,
        ),
    )
    conn.commit()
```

- [ ] **Step 4: Run state-machine tests — verify they pass**

Run: `pytest tests/db/test_state_machine.py -v`
Expected: all PASS, including the 3 new tests AND every existing test (backward-compat: every existing call site still works because `prompt_version` defaults to `None`).

- [ ] **Step 5: Run full test suite to catch any unexpected regressions**

Run: `pytest tests/ -v -x`
Expected: every test PASSES. The Task 7 orchestrator tests are the only thing that should still fail at this point because we haven't threaded `prompt_version` through the orchestrator yet — but those tests don't exist yet either, so the suite should be green.

- [ ] **Step 6: Commit**

```bash
git add ytagent/db/state_machine.py tests/db/test_state_machine.py
git commit -m "feat(db): thread prompt_version through advance_state (success + failure)"
```

---

## Task 6: Add `prompt_version` class attributes to all agents

No new test in this task — Task 7's orchestrator tests will exercise these attributes end-to-end. This task is mechanical and small.

**Files:**
- Modify: `ytagent/agents/script.py`
- Modify: `ytagent/agents/seo_thumbnail.py`
- Modify: `ytagent/agents/research.py`
- Modify: `ytagent/agents/production.py`

- [ ] **Step 1: Update `ScriptAgent`**

In `ytagent/agents/script.py`, find the class header (around line 147–148):

```python
class ScriptAgent(BaseAgent):
    ...
    name = "script"
    fixture_file = "script_fixture.json"
```

and change to:

```python
class ScriptAgent(BaseAgent):
    ...
    name = "script"
    fixture_file = "script_fixture.json"
    prompt_version = "v1"
```

- [ ] **Step 2: Update `SeoThumbnailAgent`**

In `ytagent/agents/seo_thumbnail.py`, change:

```python
    name = "seo_thumbnail"
    fixture_file = "seo_thumbnail_fixture.json"
```

to:

```python
    name = "seo_thumbnail"
    fixture_file = "seo_thumbnail_fixture.json"
    prompt_version = "v1"
```

- [ ] **Step 3: Update `ResearchAgent`**

In `ytagent/agents/research.py`, change:

```python
    name = "research"
    fixture_file = "research_fixture.json"
```

to:

```python
    name = "research"
    fixture_file = "research_fixture.json"
    prompt_version = "v1"
```

- [ ] **Step 4: Update `ProductionAgent`**

In `ytagent/agents/production.py`, change:

```python
    name = "production"
    fixture_file = "production_fixture.json"
```

to:

```python
    name = "production"
    fixture_file = "production_fixture.json"
    prompt_version: str | None = None
```

The explicit `None` makes intent clear: ProductionAgent runs no LLM, so its column stays NULL.

- [ ] **Step 5: Sanity check — agents still import and existing agent tests pass**

Run: `pytest tests/agents/ -v`
Expected: all PASS (class-attr addition is purely additive; no existing test depends on the absence of a `prompt_version` attr).

- [ ] **Step 6: Commit**

```bash
git add ytagent/agents/script.py ytagent/agents/seo_thumbnail.py ytagent/agents/research.py ytagent/agents/production.py
git commit -m "feat(agents): declare prompt_version class attribute on each agent"
```

---

## Task 7: Thread `prompt_version` through the orchestrator (TDD)

This task closes the gap surfaced in the spec self-review: `prompt_version` must record on **both** the success transition and the failure transitions, because diagnostic value is highest when a stage fails.

**Files:**
- Modify: `ytagent/orchestrator.py`
- Test: `tests/test_orchestrator.py`

- [ ] **Step 1: Write failing tests**

Append to `tests/test_orchestrator.py`:

```python
def test_orchestrator_records_prompt_version_on_success(
    conn, orchestrator, monkeypatch
):
    """Each success transition records the agent's prompt_version. Production
    has no LLM so its column stays NULL; the auto-advance into PENDING_APPROVAL
    is also NULL."""
    monkeypatch.setattr(
        ScriptAgent, "generate", lambda self, video_id=None: VALID_SCRIPT
    )
    monkeypatch.setattr(
        ProductionAgent, "produce", lambda self, video_id: _MOCK_PRODUCE_RESULT
    )
    monkeypatch.setattr(
        SeoThumbnailAgent, "generate_metadata",
        lambda self, video_id: {"mock": True},
    )

    vid = create_video(conn, "test", "pv-success")
    orchestrator.process_video(vid)

    by_to_state = {
        r["to_state"]: r["prompt_version"]
        for r in conn.execute(
            "SELECT to_state, prompt_version FROM state_transitions "
            "WHERE video_id=? ORDER BY id",
            (vid,),
        ).fetchall()
    }
    assert by_to_state["SCRIPTED"] == "v1"
    assert by_to_state["SEO_DONE"] == "v1"
    assert by_to_state["PRODUCED"] is None       # ProductionAgent has no LLM
    assert by_to_state["PENDING_APPROVAL"] is None  # auto-advance, no agent


def test_orchestrator_records_prompt_version_on_failure(
    conn, orchestrator, monkeypatch
):
    """When a stage raises, the FAILED_* transition records prompt_version too."""
    def boom(self, video_id=None):
        raise RuntimeError("script blew up")
    monkeypatch.setattr(ScriptAgent, "generate", boom)

    vid = create_video(conn, "test", "pv-failure")
    orchestrator.process_video(vid)

    row = conn.execute(
        "SELECT prompt_version, error FROM state_transitions "
        "WHERE video_id=? AND to_state='FAILED_SCRIPT'",
        (vid,),
    ).fetchone()
    assert row is not None, "expected a FAILED_SCRIPT transition row"
    assert row["prompt_version"] == "v1"
    assert "script blew up" in (row["error"] or "")
```

- [ ] **Step 2: Run tests — verify they fail**

Run: `pytest tests/test_orchestrator.py::test_orchestrator_records_prompt_version_on_success tests/test_orchestrator.py::test_orchestrator_records_prompt_version_on_failure -v`
Expected: both FAIL — the success test fails because `prompt_version` is NULL for SCRIPTED/SEO_DONE; the failure test fails for the same reason on FAILED_SCRIPT.

- [ ] **Step 3: Add an `AGENT_CLASS` lookup at module level**

In `ytagent/orchestrator.py`, find the existing `STAGE_FAIL_MAP` definition (around lines 25–30) and add a new mapping right below it:

```python
# Maps each from-state to its corresponding FAILED_* state for error handling
STAGE_FAIL_MAP = {
    PipelineState.QUEUED:      PipelineState.FAILED_SCRIPT,
    PipelineState.SCRIPTED:    PipelineState.FAILED_SEO,
    PipelineState.SEO_DONE:    PipelineState.FAILED_PRODUCTION,
}

# Maps the orchestrator's agent_name strings to their classes so we can read
# class-level attributes (e.g. prompt_version) without instantiating an agent.
# Used on both success and failure transitions, where the failure case must
# work even if the agent constructor itself raised.
AGENT_CLASS = {
    "script":        ScriptAgent,
    "seo_thumbnail": SeoThumbnailAgent,
    "production":    ProductionAgent,
}
```

- [ ] **Step 4: Update `process_video()` to capture and thread `prompt_version`**

In `ytagent/orchestrator.py:process_video()`, replace the body of the `for from_state, to_state, agent_name in PIPELINE_STAGES:` loop. The relevant section currently is roughly lines 66–143. Replace with:

```python
        for from_state, to_state, agent_name in PIPELINE_STAGES:
            row = self.conn.execute(
                "SELECT state, retry_count FROM videos WHERE id=?", (video_id,)
            ).fetchone()
            current = PipelineState(row["state"])

            if current != from_state:
                # Skip stages already passed (e.g. resuming a partial run)
                continue

            logger.info(
                f"[orchestrator] Processing video {video_id}: "
                f"{from_state.value} -> {to_state.value}"
            )

            # Capture prompt_version from the agent CLASS (not instance) so it
            # survives constructor failures. None for the auto-advance step
            # (agent_name is None) and for ProductionAgent (no LLM).
            prompt_version = (
                getattr(AGENT_CLASS[agent_name], "prompt_version", None)
                if agent_name in AGENT_CLASS
                else None
            )

            try:
                if agent_name:
                    ch = self.conn.execute(
                        "SELECT channel_id FROM videos WHERE id=?", (video_id,)
                    ).fetchone()["channel_id"]
                    if agent_name == "script":
                        agent = ScriptAgent(conn=self.conn, config=self.config, channel_id=ch)
                        agent.generate(video_id=video_id)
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
                    elif agent_name == "seo_thumbnail":
                        agent = SeoThumbnailAgent(conn=self.conn, config=self.config, channel_id=ch)
                        agent.generate_metadata(video_id=video_id)
                    else:
                        logger.info(
                            f"[orchestrator] Agent '{agent_name}' would run here (stub)"
                        )
                advance_state(
                    self.conn, video_id, to_state, prompt_version=prompt_version
                )
            except Exception as e:
                fail_state = STAGE_FAIL_MAP.get(from_state)
                # Guard: agent may have already advanced to FAILED state internally
                current_after = PipelineState(
                    self.conn.execute(
                        "SELECT state FROM videos WHERE id=?", (video_id,)
                    ).fetchone()["state"]
                )
                if current_after in FAILED_STATES:
                    logger.warning(
                        f"[orchestrator] Video {video_id} already in "
                        f"{current_after.value}, skipping redundant fail transition"
                    )
                    return current_after
                if fail_state and row["retry_count"] < self.max_retries:
                    logger.warning(
                        f"[orchestrator] Video {video_id} failed at "
                        f"{from_state.value}: {e}. Marking for retry..."
                    )
                    advance_state(
                        self.conn,
                        video_id,
                        fail_state,
                        error=str(e),
                        prompt_version=prompt_version,
                    )
                    # Return current state; caller may re-invoke process_video to retry
                else:
                    logger.error(
                        f"[orchestrator] Video {video_id} failed permanently "
                        f"at {from_state.value}: {e}"
                    )
                    if fail_state:
                        advance_state(
                            self.conn,
                            video_id,
                            fail_state,
                            error=str(e),
                            prompt_version=prompt_version,
                        )
                return PipelineState(
                    self.conn.execute(
                        "SELECT state FROM videos WHERE id=?", (video_id,)
                    ).fetchone()["state"]
                )
```

- [ ] **Step 5: Run the new tests — verify they pass**

Run: `pytest tests/test_orchestrator.py::test_orchestrator_records_prompt_version_on_success tests/test_orchestrator.py::test_orchestrator_records_prompt_version_on_failure -v`
Expected: both PASS.

- [ ] **Step 6: Run the full orchestrator test file to check for regressions**

Run: `pytest tests/test_orchestrator.py -v`
Expected: all PASS (existing tests unaffected — `advance_state` still works without the new kwarg, and the orchestrator just adds it).

- [ ] **Step 7: Run the full suite**

Run: `pytest tests/ -v -x`
Expected: all PASS.

- [ ] **Step 8: Commit**

```bash
git add ytagent/orchestrator.py tests/test_orchestrator.py
git commit -m "feat(orchestrator): record prompt_version on success + failure transitions"
```

---

## Task 8: Bench harness (TDD)

**Files:**
- Create: `scripts/__init__.py`
- Create: `scripts/bench.py`
- Test: `tests/test_bench.py`

The bench script has three pure helpers worth unit-testing in isolation: `_aggregate` (averaging math), `_read_costs` (filtering token entries by agent + timestamp), and the `YTAGENT_MOCK` guard. End-to-end behavior (running the orchestrator) is verified manually in Task 9.

- [ ] **Step 1: Promote `scripts/` to a package**

Create `scripts/__init__.py` as an empty file. This lets `from scripts import bench` work in tests.

- [ ] **Step 2: Write failing tests**

Create `tests/test_bench.py`:

```python
"""Tests for scripts/bench.py — pure helpers + safety guards."""
import json
import sys
from pathlib import Path

import pytest


def test_bench_refuses_mock_mode(monkeypatch, capsys):
    """YTAGENT_MOCK=1 must hard-fail before doing any work — fixtures are
    not representative timings and would corrupt the baseline."""
    monkeypatch.setenv("YTAGENT_MOCK", "1")
    monkeypatch.setattr(sys, "argv", ["bench.py", "--n", "1"])
    from scripts import bench
    with pytest.raises(SystemExit) as exc:
        bench.main()
    assert exc.value.code == 1
    assert "Mock fixtures" in capsys.readouterr().out


def test_aggregate_returns_empty_for_empty_input():
    from scripts import bench
    assert bench._aggregate([]) == {}


def test_aggregate_computes_averages():
    from scripts import bench
    videos = [
        {
            "total_s": 100.0,
            "stages": {
                "script":        {"duration_s": 30.0, "tok_s": 10.0},
                "seo_thumbnail": {"duration_s": 20.0, "tok_s": 15.0},
                "production":    {"duration_s": 50.0},
            },
        },
        {
            "total_s": 200.0,
            "stages": {
                "script":        {"duration_s": 60.0, "tok_s": 20.0},
                "seo_thumbnail": {"duration_s": 40.0, "tok_s": 25.0},
                "production":    {"duration_s": 100.0},
            },
        },
    ]
    agg = bench._aggregate(videos)
    assert agg["avg_total_s"] == 150.0
    assert agg["avg_script_tok_s"] == 15.0
    assert agg["avg_seo_tok_s"] == 20.0
    assert agg["avg_script_duration_s"] == 45.0
    assert agg["avg_seo_duration_s"] == 30.0
    assert agg["avg_production_duration_s"] == 75.0


def test_read_costs_filters_by_agent_and_time(tmp_path, monkeypatch):
    """_read_costs must include only entries for the requested agent whose ts
    is >= the bench-start cutoff; older entries from prior runs are ignored."""
    monkeypatch.chdir(tmp_path)
    log_dir = tmp_path / "data" / "bench-ch" / "logs"
    log_dir.mkdir(parents=True)
    (log_dir / "api_costs.json").write_text(json.dumps([
        {"ts": "2026-04-30T10:00:00", "agent": "script",        "input_tokens": 100, "output_tokens": 50},
        {"ts": "2026-04-30T11:00:00", "agent": "script",        "input_tokens": 200, "output_tokens": 80},
        {"ts": "2026-04-30T11:30:00", "agent": "seo_thumbnail", "input_tokens": 50,  "output_tokens": 30},
        {"ts": "2026-04-30T09:00:00", "agent": "script",        "input_tokens": 999, "output_tokens": 999},
    ]))
    from scripts import bench
    in_tok, out_tok = bench._read_costs("bench-ch", "script", "2026-04-30T10:00:00")
    assert in_tok == 300   # 100 + 200; the pre-window 999 is excluded
    assert out_tok == 130  # 50 + 80
```

- [ ] **Step 3: Run tests — verify they fail**

Run: `pytest tests/test_bench.py -v`
Expected: 4 tests FAIL with `ModuleNotFoundError: No module named 'scripts.bench'`.

- [ ] **Step 4: Implement `scripts/bench.py`**

Create `scripts/bench.py` with exactly this content:

```python
"""Baseline performance bench for YTAgent.

Runs the orchestrator N times against the real LM Studio backend and emits
per-stage durations, token counts, and tok/s to data/bench/bench-<ISO>.json.
This file is the comparison anchor for Week 2's llama-server migration.

Refuses to run in YTAGENT_MOCK=1: fixture timings are not representative.
"""
import argparse
import json
import os
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

from rich.console import Console
from rich.table import Table

from ytagent.config.loader import load_config
from ytagent.db.schema import init_db
from ytagent.orchestrator import Orchestrator


def _git_sha() -> str:
    try:
        r = subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"],
            capture_output=True, text=True, check=True,
        )
        return r.stdout.strip()
    except Exception:
        return "unknown"


def _stage_duration_s(conn, video_id: int, from_state: str, to_state: str):
    """Difference between the ts the pipeline entered to_state and the ts it
    entered from_state. Returns None if either timestamp is missing.

    For QUEUED → SCRIPTED, the "from" timestamp is videos.created_at because
    QUEUED is the initial state and has no prior transition row.
    """
    rows = conn.execute(
        "SELECT to_state, ts FROM state_transitions "
        "WHERE video_id=? ORDER BY id ASC",
        (video_id,),
    ).fetchall()
    ts_by_state = {r["to_state"]: r["ts"] for r in rows}

    if from_state == "QUEUED":
        v = conn.execute(
            "SELECT created_at FROM videos WHERE id=?", (video_id,)
        ).fetchone()
        from_ts = v["created_at"] if v else None
    else:
        from_ts = ts_by_state.get(from_state)
    to_ts = ts_by_state.get(to_state)

    if not from_ts or not to_ts:
        return None
    return (
        datetime.fromisoformat(to_ts) - datetime.fromisoformat(from_ts)
    ).total_seconds()


def _read_costs(channel_id: str, agent: str, since_iso: str) -> tuple[int, int]:
    """Sum input + output tokens for an agent's calls at or after since_iso.

    Reads data/{channel_id}/logs/api_costs.json (the durable per-call log
    written by BaseAgent._append_cost_log). Phoenix can't be the source here:
    Phoenix's storage is in-memory and clears between runs.
    """
    p = Path(f"data/{channel_id}/logs/api_costs.json")
    if not p.exists():
        return 0, 0
    entries = json.loads(p.read_text())
    in_tok = 0
    out_tok = 0
    for e in entries:
        if e.get("agent") == agent and e.get("ts", "") >= since_iso:
            in_tok += e.get("input_tokens", 0)
            out_tok += e.get("output_tokens", 0)
    return in_tok, out_tok


def _bench_one(conn, orchestrator, channel_id: str, i: int) -> dict:
    started = datetime.utcnow().isoformat()
    topic_slug = f"bench-{i}-{datetime.utcnow().strftime('%Y%m%dT%H%M%S')}"
    final = orchestrator.run(topic_slug=topic_slug, channel_id=channel_id)
    if final is None:
        raise RuntimeError("Orchestrator returned None — no video created")

    vid_row = conn.execute(
        "SELECT id FROM videos WHERE topic_slug=? ORDER BY id DESC LIMIT 1",
        (topic_slug,),
    ).fetchone()
    if not vid_row:
        raise RuntimeError(f"Bench video for topic {topic_slug} not found")
    video_id = vid_row["id"]

    stages: dict = {}
    for stage_name, from_s, to_s in [
        ("script",        "QUEUED",   "SCRIPTED"),
        ("seo_thumbnail", "SCRIPTED", "SEO_DONE"),
        ("production",    "SEO_DONE", "PRODUCED"),
    ]:
        d = _stage_duration_s(conn, video_id, from_s, to_s)
        stage: dict = {"duration_s": d}
        if stage_name in ("script", "seo_thumbnail"):
            in_tok, out_tok = _read_costs(channel_id, stage_name, started)
            stage["tokens_in"] = in_tok
            stage["tokens_out"] = out_tok
            if d and d > 0:
                stage["tok_s"] = round((in_tok + out_tok) / d, 2)
            else:
                stage["tok_s"] = None
        stages[stage_name] = stage

    total = sum((s["duration_s"] or 0) for s in stages.values())
    return {
        "video_id": video_id,
        "topic_slug": topic_slug,
        "stages": stages,
        "total_s": round(total, 2),
    }


def _aggregate(videos: list[dict]) -> dict:
    if not videos:
        return {}

    def avg(key_path: list[str]):
        vals = []
        for v in videos:
            cur: object = v
            for k in key_path:
                cur = cur.get(k) if isinstance(cur, dict) else None
                if cur is None:
                    break
            if cur is not None:
                vals.append(cur)
        return round(sum(vals) / len(vals), 2) if vals else None

    return {
        "avg_total_s":              avg(["total_s"]),
        "avg_script_tok_s":         avg(["stages", "script", "tok_s"]),
        "avg_seo_tok_s":            avg(["stages", "seo_thumbnail", "tok_s"]),
        "avg_script_duration_s":    avg(["stages", "script", "duration_s"]),
        "avg_seo_duration_s":       avg(["stages", "seo_thumbnail", "duration_s"]),
        "avg_production_duration_s":avg(["stages", "production", "duration_s"]),
    }


def main():
    parser = argparse.ArgumentParser(
        description="YTAgent baseline performance bench",
    )
    parser.add_argument("--n", type=int, default=3,
                        help="Number of videos to bench (default 3)")
    parser.add_argument("--db", default="data/ytagent.db",
                        help="SQLite DB path (default data/ytagent.db)")
    parser.add_argument("--channel", default=None,
                        help="Channel id (default from config)")
    args = parser.parse_args()

    if os.getenv("YTAGENT_MOCK", "").strip() == "1":
        print("ERROR: Mock fixtures are not representative; unset YTAGENT_MOCK")
        sys.exit(1)

    config = load_config()
    channel_id = args.channel or config.default_channel_id

    conn = init_db(args.db)
    orchestrator = Orchestrator(conn, config)

    console = Console()
    videos: list[dict] = []
    for i in range(args.n):
        console.print(f"[bold]Bench video {i + 1}/{args.n}[/bold]")
        result = _bench_one(conn, orchestrator, channel_id, i)
        videos.append(result)

    out = {
        "ts":       datetime.now(timezone.utc).isoformat(),
        "git_sha":  _git_sha(),
        "model":    config.agents.lm_studio_model,
        "n_videos": args.n,
        "videos":   videos,
        "aggregate": _aggregate(videos),
    }

    out_dir = Path("data/bench")
    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / (
        "bench-"
        + datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        + ".json"
    )
    out_path.write_text(json.dumps(out, indent=2))

    table = Table(title="Bench Summary")
    table.add_column("Metric")
    table.add_column("Value")
    for k, v in out["aggregate"].items():
        table.add_row(k, str(v))
    console.print(table)
    console.print(f"[green]Wrote {out_path}[/green]")


if __name__ == "__main__":
    main()
```

- [ ] **Step 5: Run tests — verify they pass**

Run: `pytest tests/test_bench.py -v`
Expected: 4 tests PASS.

- [ ] **Step 6: Run the full suite**

Run: `pytest tests/ -v -x`
Expected: all PASS.

- [ ] **Step 7: Commit**

```bash
git add scripts/__init__.py scripts/bench.py tests/test_bench.py
git commit -m "feat(bench): add scripts/bench.py baseline harness for Week 2 comparison"
```

---

## Task 9: End-to-end smoke test (manual)

This is the stop-and-review checkpoint from the spec. It is **not** automated — the success criterion ("a real Phoenix trace shows up at :6006 with prompt, response, tokens, and latency") cannot be asserted from a unit test, and the spec explicitly calls out: "Look at one Phoenix trace before continuing. There will be surprises."

**Files:** none modified. This is verification only.

- [ ] **Step 1: Confirm LM Studio is running with Gemma 4**

Open LM Studio's local server tab. Confirm it is listening at `http://localhost:1234` and that `gemma-4` (or the model id from `config.agents.lm_studio_model`) is loaded.

- [ ] **Step 2: Run the demo with Phoenix enabled**

PowerShell:

```powershell
$env:YTAGENT_PHOENIX = "1"
Remove-Item Env:\YTAGENT_MOCK -ErrorAction SilentlyContinue
python -m ytagent demo
```

Expected output (in order):
- Startup-checks rich table prints (Python version PASS, ffmpeg / espeak-ng PASS or WARN).
- A loguru line `[telemetry] Phoenix at http://localhost:6006`.
- Orchestrator logs for the demo video advancing through QUEUED → SCRIPTED → SEO_DONE → PRODUCED → PENDING_APPROVAL.

If you instead see `[telemetry] Phoenix init failed; continuing without traces: …`, Phoenix's port is busy or the package didn't install — investigate before proceeding (likely re-run `pip install arize-phoenix`).

- [ ] **Step 3: Inspect a trace at localhost:6006**

Open http://localhost:6006 in a browser. You should see at least one trace per LLM-using stage (script + seo_thumbnail). Click into a span and confirm:
- Prompt and response text are captured
- `prompt_tokens` and `completion_tokens` are present
- Latency (`duration` field) is non-zero

If any of these are missing, OpenAIInstrumentor isn't catching the call — verify by greppping for `chat.completions.create` in `ytagent/agents/{base,script,seo_thumbnail}.py` and confirming each path uses an OpenAI client instance (not a raw HTTP call).

- [ ] **Step 4: Verify schema columns are populated end-to-end**

Run from a fresh shell:

```powershell
python -c "import sqlite3; c=sqlite3.connect('data/ytagent.db'); c.row_factory=sqlite3.Row; rows=c.execute('SELECT to_state, prompt_version, ts FROM state_transitions ORDER BY id DESC LIMIT 6').fetchall(); [print(dict(r)) for r in rows]"
```

Expected: the latest transitions (PENDING_APPROVAL, PRODUCED, SEO_DONE, SCRIPTED) appear; `SCRIPTED` and `SEO_DONE` rows have `prompt_version='v1'`, `PRODUCED` and `PENDING_APPROVAL` have `prompt_version=None`.

- [ ] **Step 5: Run the bench harness**

```powershell
python scripts/bench.py --n 3
```

Expected:
- Three "Bench video i/3" lines, each ending with the orchestrator's `Video N reached state: PENDING_APPROVAL` log.
- A rich "Bench Summary" table with non-null `avg_*` numbers.
- A green "Wrote data/bench/bench-YYYYMMDDTHHMMSSZ.json" line.

Open the JSON. Confirm:
- `aggregate.avg_total_s` is non-null and roughly matches your wall-clock observation
- Each `videos[].stages.script.tok_s` is a real number (not `null`)
- `videos[].stages.production` has `duration_s` but no `tok_s` (no LLM)

If `tok_s` is `null` for the LLM stages, the `_read_costs` time-window filter is excluding everything — the most likely cause is a clock-skew or ISO-format mismatch between `_bench_one`'s `started` (UTC `datetime.utcnow().isoformat()`) and the entries written by `_append_cost_log` (also UTC `datetime.utcnow().isoformat()`). They should agree; if not, log both timestamps to compare.

- [ ] **Step 6: Document any surprises**

Append a short note to the spec under a new "Smoke-test surprises" section, or to a follow-up file under `docs/superpowers/notes/`. The roadmap explicitly expects 2-3 surprises here ("There will be surprises") — this is data, not failure.

- [ ] **Step 7: Commit the bench baseline**

```bash
git add data/bench/
git commit -m "chore(bench): commit Week 1 baseline bench file"
```

(If `data/bench/` is gitignored, leave it un-committed and instead reference the path in the smoke-test note. Check `.gitignore` first.)

---

## Self-Review Notes

- **Spec coverage:** every section/requirement in `docs/superpowers/specs/2026-04-30-week1-observability-design.md` maps to a task — Goal/Architecture (Tasks 2-3), schema migrations (Task 4), `prompt_version` semantics (Tasks 5-7), file-level changes (1-8), bench harness (Task 8), error handling (covered by Task 2's failure-swallow test, Task 4's idempotency test, and Task 7's class-lookup-on-failure-path), testing strategy (per-task TDD), out-of-scope items (deliberately not addressed), stop-and-review (Task 9).
- **Failure-path gap:** the spec self-review caught that `prompt_version` should also thread through the failure-path `advance_state()` calls. This plan handles it via Task 5's third test (`test_advance_state_prompt_version_on_failure_path`), Task 7's `test_orchestrator_records_prompt_version_on_failure`, and the `AGENT_CLASS` class-level lookup pattern — which works even when the agent constructor itself raises.
- **Type consistency:** `init_tracing(enabled: bool) -> bool` — same signature in tests and implementation. `advance_state(... prompt_version: str | None = None)` — same kwarg name in DB tests, orchestrator tests, and implementation. `AGENT_CLASS` keys (`"script"`, `"seo_thumbnail"`, `"production"`) match the strings already in `PIPELINE_STAGES`. Bench helpers (`_aggregate`, `_read_costs`, `_stage_duration_s`, `_bench_one`) are referenced consistently between tests and implementation.

---

## Related

- Spec: `docs/superpowers/specs/2026-04-30-week1-observability-design.md`
- Roadmap: `D:\Dillan Stuff\10 Projects\YouTube Agent\Research\Improvement Roadmap.md` (Week 1)
- Eval verdict: `D:\Dillan Stuff\10 Projects\YouTube Agent\Research\Evaluation & Observability.md`
- LLM entry points: `ytagent/agents/base.py:85`, `ytagent/agents/script.py:354`, `ytagent/agents/seo_thumbnail.py:389`
- DB layer: `ytagent/db/schema.py`, `ytagent/db/state_machine.py:49`
