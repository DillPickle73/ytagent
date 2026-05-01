---
status: design
created: 2026-04-30
topic: week1-observability
roadmap_ref: D:\Dillan Stuff\10 Projects\YouTube Agent\Research\Improvement Roadmap.md
---

# Week 1 — Observability Foundation

## Goal

Instrument the pipeline so every later improvement (llama-server perf, memory, DSPy) can be measured instead of guessed at. This week is the substrate; nothing else gets built on top until traces, schema columns, and a baseline bench file exist.

Roadmap context: "Observability first. You cannot improve what you can't measure. Phoenix in week 1 turns every later change from 'did it help?' into a graphable answer."

## Success criteria

1. `YTAGENT_PHOENIX=1 python -m ytagent demo` produces visible traces at `localhost:6006` showing prompt, response, tokens, and latency for every LLM call (script + seo_thumbnail during the demo run; research traces appear when `orchestrator.run_research()` runs separately).
2. SQLite schema includes `state_transitions.prompt_version TEXT` and `videos.verified_at TEXT`; running `init_db()` against an already-migrated database is a no-op (idempotent).
3. `python scripts/bench.py --n 3` produces a baseline JSON file at `data/bench/bench-<ISO-timestamp>.json` containing per-stage durations, token counts, and tok/s. This file is the comparison anchor for Week 2's llama-server migration.
4. All new and extended tests pass.

## Architecture

### New module: `ytagent/telemetry.py`

Single-responsibility module containing one function:

```python
def init_tracing(enabled: bool = False) -> bool:
    """Boot Phoenix and patch the OpenAI SDK if enabled.

    Returns True if instrumentation was successfully activated, False otherwise.
    Failure is non-fatal: logs a warning and returns False so the pipeline
    continues without traces.
    """
```

Called once from `ytagent/__main__.py:main()` after `run_startup_checks()`. Reads the `YTAGENT_PHOENIX` environment variable; passes the parsed boolean into `init_tracing`.

### Why a module instead of inlining

- Telemetry is process-global state; a function makes the lifecycle obvious (call once, never again).
- Future custom spans (wan2gp duration, Kokoro TTS duration in Week 6) will live in this module — pre-creating it now costs ~10 lines and avoids a refactor later.
- Testable in isolation: `tests/test_telemetry.py` can assert instrumentation activated without booting the full pipeline.

### Why instrument the OpenAI SDK (not BaseAgent)

`ScriptAgent._call_with_tools()` calls `self._client.chat.completions.create(...)` directly to access the raw response object for `response_format` plumbing — it does not go through `BaseAgent.call()`. Wrapping `BaseAgent.call()` would miss those calls.

`OpenAIInstrumentor().instrument()` patches the SDK at the class level, so every code path that ever instantiates an OpenAI client emits spans automatically — including future agents that haven't been written yet. This follows the OpenTelemetry "instrument the dependency, not the caller" principle.

## Data flow

```
python -m ytagent demo
  ├─ run_startup_checks()
  ├─ init_tracing(enabled=os.getenv("YTAGENT_PHOENIX") == "1")
  │   ├─ if disabled: return False, do nothing
  │   ├─ px.launch_app()                          # boots local UI on :6006
  │   ├─ OpenAIInstrumentor().instrument()        # patches OpenAI SDK globally
  │   └─ logger.info("[telemetry] Phoenix at http://localhost:6006")
  ├─ init_db()                                    # runs schema + migrations
  └─ Orchestrator(conn, config).run(...)
        └─ each agent.client.chat.completions.create(...)
              └─ OpenAIInstrumentor emits OpenTelemetry span
                    └─ Phoenix in-memory backend
                          └─ visible at :6006
```

## Schema migrations

Two additive `ALTER TABLE` statements appended to `init_db()` in `ytagent/db/schema.py`:

```python
try:
    conn.execute("ALTER TABLE state_transitions ADD COLUMN prompt_version TEXT")
except sqlite3.OperationalError:
    pass  # column already exists
try:
    conn.execute("ALTER TABLE videos ADD COLUMN verified_at TEXT")
except sqlite3.OperationalError:
    pass  # column already exists
```

SQLite has no `ADD COLUMN IF NOT EXISTS`. The exception-swallow pattern is the canonical workaround and is fully idempotent.

### `prompt_version` semantics

- Type: `TEXT`, nullable. Default `NULL`.
- Source: each agent class declares `prompt_version: str = "v1"` as a class attribute. Bumped manually (`v1` → `v2`) when a developer edits the agent's system prompt.
- Recorded by: `advance_state()` writes `prompt_version` into the `state_transitions` row alongside the from/to states.
- Convention: bumping `prompt_version` commits the developer to running the eval suite (Week 5) before merging. The discipline is the point; auto-hashing the prompt content would skip this gate.

### `verified_at` semantics

- Type: `TEXT`, nullable. Default `NULL`.
- Set by: nothing this week. Schema-now / wire-later.
- Future use (Weeks 3-4): when the Pydantic validation layer lands, the orchestrator sets `verified_at = datetime.utcnow().isoformat()` after each stage's output passes its schema check.

## File-level changes

### NEW

- `ytagent/telemetry.py` (~30 lines)
- `scripts/bench.py` (~80 lines)
- `tests/test_telemetry.py`
- `tests/test_bench.py`

### MODIFIED

- `ytagent/__main__.py` — call `init_tracing()` after startup checks.
- `ytagent/db/schema.py` — append two ALTER TABLE migrations to `init_db()`.
- `ytagent/db/state_machine.py` — extend `advance_state()` signature: `advance_state(conn, video_id, to_state, error=None, prompt_version=None)`. Insert `prompt_version` into the `state_transitions` row.
- `ytagent/orchestrator.py` — in `process_video()`, after each agent runs, read `getattr(agent, "prompt_version", None)` and pass it to `advance_state()`.
- `ytagent/agents/script.py` — add class attribute `prompt_version: str = "v1"`.
- `ytagent/agents/seo_thumbnail.py` — add class attribute `prompt_version: str = "v1"`.
- `ytagent/agents/research.py` — add class attribute `prompt_version: str = "v1"` (used for trace tagging only; research has no state transition).
- `ytagent/agents/production.py` — add class attribute `prompt_version: str | None = None` (no LLM call; column stays NULL).
- `tests/db/test_schema.py` — assert both new columns exist; assert idempotency.
- `tests/db/test_state_machine.py` — assert `prompt_version` round-trips through `advance_state()`.
- `tests/test_orchestrator.py` — assert `state_transitions.prompt_version` matches `agent.prompt_version` after a full pipeline run.
- `requirements.txt` — add `arize-phoenix` and `openinference-instrumentation-openai` to dev dependencies.

## Bench harness — `scripts/bench.py`

### CLI

```bash
python scripts/bench.py --n 3 [--db data/ytagent.db] [--channel default]
```

### Behavior

1. Refuses to run if `YTAGENT_MOCK=1` (mock fixtures are not representative timings).
2. Initializes a Database (defaulting to `data/ytagent.db`).
3. Runs `Orchestrator.run(topic_slug=f"bench-{i}-{timestamp}")` `N` times.
4. For each completed video, queries `state_transitions` for per-stage durations:
   - script duration = `ts(SCRIPTED) - ts(QUEUED)`
   - seo_thumbnail duration = `ts(SEO_DONE) - ts(SCRIPTED)`
   - production duration = `ts(PRODUCED) - ts(SEO_DONE)`
5. Reads `data/{channel_id}/logs/api_costs.json` for per-stage token counts (filter by `agent` field and the timestamp window of the bench run).
6. Computes `tok_s = (input_tokens + output_tokens) / duration_s` per LLM stage.
7. Writes results to `data/bench/bench-<ISO-timestamp>.json`.
8. Prints a Rich table summary to stdout.

### Output schema

```json
{
  "ts": "2026-04-30T14:30:00Z",
  "git_sha": "<HEAD>",
  "model": "gemma-4",
  "n_videos": 3,
  "videos": [
    {
      "video_id": 42,
      "topic_slug": "bench-0-...",
      "stages": {
        "script":        {"duration_s": 37.5, "tokens_in": 950, "tokens_out": 539, "tok_s": 14.4},
        "seo_thumbnail": {"duration_s": 22.1, "tokens_in": 410, "tokens_out": 323, "tok_s": 14.6},
        "production":    {"duration_s": 295.0}
      },
      "total_s": 354.6
    }
  ],
  "aggregate": {
    "avg_total_s": 354.6,
    "avg_script_tok_s": 14.4,
    "avg_seo_tok_s": 14.6,
    "avg_script_duration_s": 37.5,
    "avg_seo_duration_s": 22.1,
    "avg_production_duration_s": 295.0
  }
}
```

### Why JSON (not just stdout)

Week 2's llama-server migration needs a comparison baseline. Persisted bench files allow `bench.py --diff data/bench/bench-pre.json data/bench/bench-post.json` (future addition) or simple `jq` queries.

### Why `api_costs.json` (not Phoenix) for token data

Phoenix's storage is in-memory by default and clears between runs. `BaseAgent._append_cost_log()` already writes durable per-call token counts to `data/{channel_id}/logs/api_costs.json` — that file is structured, persistent, and already correct. Phoenix is for trace exploration; `api_costs.json` is for batch accounting.

## Error handling

The load-bearing principle: **observability never blocks the pipeline.** A 6-minute video production run cannot fail because Phoenix's port is in use.

| Failure mode | Behavior |
|---|---|
| `arize-phoenix` not installed | `init_tracing` catches `ImportError`, logs warning, returns False |
| Port 6006 in use | Phoenix raises; caught, logged, returns False |
| `OpenAIInstrumentor` patch fails | Caught, logged, returns False; pipeline continues with no traces |
| Schema migration on already-migrated DB | `OperationalError` swallowed; idempotent |
| Old agent without `prompt_version` attribute | `getattr(agent, "prompt_version", None)` returns None; column stores NULL |
| Bench script in mock mode | Hard error: "Mock fixtures are not representative; unset YTAGENT_MOCK" |
| Bench script with empty queue | Hard error: "Run research first or pass --topic" |

## Testing strategy

| Test file | Cases |
|---|---|
| `tests/test_telemetry.py` | `init_tracing(enabled=False)` returns False, no-op; `init_tracing(enabled=True)` returns True and OpenAI SDK reports `is_instrumented_by_opentelemetry`; missing `arize-phoenix` package raises ImportError caught and returns False |
| `tests/db/test_schema.py` (extend) | After `init_db()`, both columns exist via `PRAGMA table_info()`; calling `init_db()` twice does not raise |
| `tests/db/test_state_machine.py` (extend) | `advance_state(..., prompt_version="v1")` writes the value to `state_transitions`; default `None` writes NULL; backward-compat: existing call sites without the param work |
| `tests/test_orchestrator.py` (extend) | After `process_video()` completes, `state_transitions.prompt_version` for the script transition equals `ScriptAgent.prompt_version` |
| `tests/test_bench.py` | Bench with `YTAGENT_MOCK=1` raises; bench output file matches schema; aggregate calculations correct given known inputs |

## Out of scope

| Item | Deferred to |
|---|---|
| DeepEval regression tests | Week 5 |
| Pairwise hook scoring (n=3 sample, judge picks winner) | Week 5 |
| Cloud-judge weekly 10% sample (GPT-4o / Claude 3.5) | Week 5 |
| Pydantic schema validation + `verified_at` population | Weeks 3-4 |
| Custom non-LLM spans (wan2gp clip duration, Kokoro TTS duration) | Week 6 |
| Phoenix persistence beyond in-memory | Never (use `api_costs.json` for durable logs) |
| Migration framework (Alembic, etc.) | Never (try/except ALTER is sufficient at this scale) |

## Stop-and-review checkpoint

Per the roadmap: "Look at one Phoenix trace before continuing. There will be surprises."

After Week 1 ships, before starting Week 2 (llama-server migration), run a real video through the pipeline with `YTAGENT_PHOENIX=1` and inspect at least one trace. Document any surprises in a follow-up note.

## Related

- `D:\Dillan Stuff\10 Projects\YouTube Agent\Research\Improvement Roadmap.md` — Week 1 unchecked items
- `D:\Dillan Stuff\10 Projects\YouTube Agent\Research\Evaluation & Observability.md` — verdict + Phoenix rationale
- `ytagent/agents/base.py:85` — single LLM entry point (BaseAgent.call)
- `ytagent/agents/script.py:354` — secondary LLM entry point (direct client call)
- `ytagent/db/schema.py` — schema definitions
- `ytagent/db/state_machine.py:49` — `advance_state()` signature
