---
phase: 08-wan2gp-video-clip-integration
plan: 03
subsystem: agents + config
tags: [wan2gp, subprocess, ipc, VIDG-01, CONF-02, T-08-01, T-08-02, T-08-03, T-08-04]
dependency_graph:
  requires:
    - 08-01  # settings schema + venv-compat verdicts drove the subprocess pivot
    - 08-02  # Wan2gpConfig base class that this plan extends with python_path
  provides:
    - Wan2gpClient subprocess driver (consumed by 08-04 produce())
    - Wan2gpUnavailable exception (caught by 08-04 to route to Pillow fallback)
    - sanitize_wan2gp_prompt (boundary sanitizer for T-08-03)
    - _wan2gp_worker.py persistent JSON worker (runs under WAN2GP_PYTHON)
    - Wan2gpConfig.python_path + connect_timeout_s + close_timeout_s fields
    - WAN2GP_PYTHON env-var documentation in .env.example
  affects:
    - ytagent/config/models.py (Wan2gpConfig additive fields)
    - ytagent/agents/wan2gp_client.py (new module)
    - ytagent/agents/_wan2gp_worker.py (new module, runs under wan2gp conda env)
    - .env.example (new WAN2GP_PYTHON line)
    - tests/agents/test_wan2gp_client.py (new test file)
tech_stack:
  added: []
  patterns:
    - Subprocess IPC via line-delimited JSON over stdin/stdout (parent side: threaded
      readline with wall-clock timeout; worker side: blocking for-line-in-stdin loop)
    - Kill-escalation lifecycle: polite close op -> stdin.close -> wait(close_timeout_s)
      -> terminate() -> wait(5s) -> kill() -> wait(5s)
    - Model-preset object load via defaults/{model_name}.json (08-01 Task 1 finding:
      `model` is an object literal, not the string "ltx2_distilled")
    - Threaded stderr drain (daemon thread) so worker stderr never blocks the protocol
    - FakePopen test double: swap subprocess.Popen, pre-program stdout lines
key_files:
  created:
    - ytagent/agents/wan2gp_client.py
    - ytagent/agents/_wan2gp_worker.py
    - tests/agents/test_wan2gp_client.py
  modified:
    - ytagent/config/models.py
    - .env.example
decisions:
  - "Kept `python_path` keyword-only with default '' so 08-04's positional-arg caller
    signature remains backwards-compatible; fail-closed at connect() if empty"
  - "Deferred `from shared.api import init` into worker's main() body (not module top)
    so py_compile works in any environment without wan2gp installed"
  - "Used threaded readline pattern for `_recv` because subprocess.Popen.stdout.readline()
    has no non-blocking variant; wall-clock deadline via Thread.join(timeout=...)"
  - "Stderr drain wrapped in try/except (ValueError, OSError) to survive pipe closure
    during shutdown without spurious warnings"
metrics:
  duration_seconds: 540
  completed_date: "2026-04-17"
  tasks_completed: 4
  tests_added: 22
  tests_total_after: 158
---

# Phase 8 Plan 3: Wan2gpClient Subprocess Driver Summary

Ship the Wan2gpClient wrapper as a subprocess-driven adapter that survives the
wan2gp/YTAgent moviepy version conflict by spawning the wan2gp conda env python
as a persistent line-delimited JSON worker.

## What Was Built

### Task 1 — Wan2gpConfig.python_path + timeouts + .env.example (commit `4f56f47`)

- `ytagent/config/models.py`: added three additive fields to `Wan2gpConfig`:
  - `python_path: str = ""` (absolute path to wan2gp conda env python.exe)
  - `connect_timeout_s: int = 120` (worker init handshake budget)
  - `close_timeout_s: int = 15` (graceful close budget before kill-escalate)
- `.env.example`: added documented `WAN2GP_PYTHON=` line with example Windows path
  comment, preserving existing `WAN2GP_ROOT`/`USE_AI_VIDEO`/`WAN2GP_MODEL` block.

Verification: `python -c "from ytagent.config.models import Wan2gpConfig; c = Wan2gpConfig(); assert c.python_path == ''; assert c.connect_timeout_s == 120; assert c.close_timeout_s == 15"` exits 0. Unknown-field strict mode preserved (still raises `ValidationError`).

### Task 2 — _wan2gp_worker.py subprocess entry point (commit `2486a41`)

- `ytagent/agents/_wan2gp_worker.py` (143 lines): self-contained worker runs under
  `WAN2GP_PYTHON`. No YTAgent imports. Deferred `from shared.api import init` into
  `main()` body so `py_compile` works without wan2gp installed.
- Protocol: reads one JSON line from stdin, writes one JSON line to stdout with
  `flush=True`. Services three ops: `init`, `run_task`, `close`.
- `run_task` translates `GenerationResult` into `{"status":"ok","generated_files":[...]}`
  or `{"status":"error","errors":[...]}`; extracts `err.message` where present.
- EOF cleanup block (`finally`) attempts `session.close()` even on unclean shutdown
  to preserve the VRAM-release invariant (SC4).

Verification: `python -c "import py_compile; py_compile.compile('ytagent/agents/_wan2gp_worker.py', doraise=True)"` exits 0. No YTAgent imports: `grep -E "^(from|import) ytagent"` returns nothing.

### Task 3 — Wan2gpClient subprocess driver (commit `eaa9669`)

- `ytagent/agents/wan2gp_client.py` (465 lines): `Wan2gpClient`, `Wan2gpUnavailable`,
  `sanitize_wan2gp_prompt`. Public interface for 08-04:
  - `connect() -> None` (spawns worker, awaits init handshake)
  - `generate_clip(prompt, output_path, seed=None) -> Path`
  - `close() -> None` (idempotent, kill-escalates)
- `_validate_root` + `_validate_python` with `Path.resolve(strict=True)` before any
  `subprocess.Popen` call (T-08-02). Requires `wgp.py` marker inside resolved root.
- `_spawn_worker` uses list-form argv: `[resolved_python, "-u", _WORKER_MODULE, resolved_root]`.
  `shell=False` (default). `text=True`, `bufsize=1`, `errors="replace"` for safe line I/O.
- Stderr drained on background daemon thread; pipe-closure exceptions swallowed
  during shutdown.
- `_recv` uses threaded readline pattern with wall-clock deadline; raises
  `Wan2gpUnavailable` on timeout or EOF.
- `_load_model_preset` loads `defaults/{model_name}.json` from resolved root and
  extracts the `model` object (08-01 Task 1 finding: `model` is an object literal,
  not a string). Graceful fallback to `{"architecture": model_name}` if the preset
  is missing or malformed.
- `_ensure_portrait_resolution` writes `{root}/resolutions.json` with `["720x1280
  (9:16, portrait)", "720x1280"]` entry if absent; idempotent on re-connect.
- `close()` kill-escalation: close op -> `stdin.close()` -> `wait(close_timeout_s)`
  -> `terminate()` -> `wait(5s)` -> `kill()` -> `wait(5s)`.

Verification: `python -c "from ytagent.agents.wan2gp_client import Wan2gpClient, Wan2gpUnavailable, sanitize_wan2gp_prompt"` exits 0. Sanitizer spot-check: `sanitize_wan2gp_prompt('a\x00b\x0ac') == 'ab\nc'`.

### Task 4 — tests/agents/test_wan2gp_client.py (commit `fe821a8`)

- 22 tests in 4 groupings: sanitizer (5), T-08-01 fail-closed (4), T-08-02 traversal (1),
  T-08-04 list-argv (1), connect lifecycle (4), generate_clip (4), close (3).
- `FakePopen` + `_FakeStdin` + `_FakeStdout` drop-in test doubles swap
  `mod.subprocess.Popen` so no real child is spawned and no wan2gp install is needed.
- `fake_wan2gp_root` fixture materializes a `tmp_path` as a valid root with
  `wgp.py` + `defaults/ltx2_distilled.json` matching the 08-SETTINGS-SCHEMA.md shape.
- `fake_python` fixture creates a stand-in `.exe` file (never actually executed).
- `_StubbornPopen` subclass in `test_close_kill_escalates_on_timeout` raises
  `TimeoutExpired` on the first `wait()` to force the `terminate()` branch.

Verification: `pytest tests/agents/test_wan2gp_client.py -x` — 22 passed in 1.84s.
Full suite: `pytest tests/ -x` — 158 passed in 4.83s (no regressions).

## Wan2gpClient Public Interface (As Shipped)

```python
from ytagent.agents.wan2gp_client import (
    Wan2gpClient, Wan2gpUnavailable, sanitize_wan2gp_prompt,
)

client = Wan2gpClient(
    root: str,                                 # WAN2GP_ROOT
    output_dir: str,                           # where wan2gp drops MP4s
    model: str = "ltx2_distilled",             # preset name for defaults/*.json
    resolution: str = "720x1280",
    video_length: int = 241,                   # frames @ 24fps ~= 10.04s
    num_inference_steps: int = 8,
    guidance_scale: float = 3.0,
    seed: int = -1,                            # -1 = random
    negative_prompt: str = "text, watermark, logo, subtitle, blurry, low quality",
    connect_timeout_s: float = 120.0,
    generation_timeout_s: float = 180.0,
    close_timeout_s: float = 15.0,
    *,
    python_path: str = "",                     # WAN2GP_PYTHON (keyword-only)
)
client.connect()                               # raises Wan2gpUnavailable on failure
client.generate_clip(prompt, output_path, seed=None) -> Path
client.close()                                 # idempotent
```

## IPC Protocol (As Implemented)

Identical to the plan's specification — no deviations.

**Parent -> Worker (line-delimited JSON, UTF-8, one message per line):**
```json
{"op":"init","root":"<abs>","output_dir":"<abs>"}
{"op":"run_task","settings":{"model":{...},"prompt":"...","resolution":"720x1280","video_length":241,"num_inference_steps":8,"guidance_scale":3.0,"seed":-1,"negative_prompt":"..."}}
{"op":"close"}
```

**Worker -> Parent:**
```json
{"status":"ok","op":"init"}
{"status":"ok","op":"run_task","generated_files":["<abs path to mp4>"]}
{"status":"error","op":"run_task","errors":["CUDA OOM","..."]}
{"status":"ok","op":"close"}
```

Error responses also carry an optional `"traceback"` field (truncated to 3 frames).

## Settings-Key Compliance vs 08-SETTINGS-SCHEMA.md

| Key | Source | Notes |
|-----|--------|-------|
| `model` | object literal from `defaults/{model_name}.json` | 08-01 Task 1 correction respected — NOT the string "ltx2_distilled" |
| `prompt` | sanitized via `sanitize_wan2gp_prompt` | verbatim key name |
| `resolution` | constructor kwarg | optional override per 08-SETTINGS-SCHEMA.md |
| `video_length` | constructor kwarg | verbatim key name (defaults file match) |
| `num_inference_steps` | constructor kwarg | verbatim key name (defaults file match) |
| `guidance_scale` | constructor kwarg | optional override per 08-SETTINGS-SCHEMA.md |
| `seed` | constructor kwarg + per-call override | optional override |
| `negative_prompt` | constructor kwarg | optional override |

**Model-object fallback:** if the preset file is missing/unreadable/non-object, the
client falls back to `{"architecture": model_name}` and logs a warning. This keeps
the client functional in minimal-install scenarios while preserving the defensive
posture around wan2gp's internal resolver.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 2 - Missing critical functionality] Stderr drain resilience**
- **Found during:** Task 3 code review against threading patterns
- **Issue:** `_drain_stderr` used a bare `for line in stderr:` loop that can raise
  `ValueError: I/O operation on closed file` if the worker's stderr pipe is closed
  while the daemon thread is mid-read during shutdown.
- **Fix:** Wrapped the iteration in `try/except (ValueError, OSError): pass` and
  guarded against `stderr is None`. Pipe closure during shutdown is benign.
- **Files modified:** `ytagent/agents/wan2gp_client.py`
- **Commit:** `eaa9669`

**2. [Rule 3 - Blocking issue] Deferred `from shared.api import init` in worker**
- **Found during:** Task 2 action text review
- **Issue:** The plan's action shows `from shared.api import init as _wan2gp_init`
  inside `main()` after `sys.path.insert`. If placed at module top level, `py_compile`
  under YTAgent's venv (which lacks `shared.api`) would fail the acceptance check.
- **Fix:** Kept the import inside `main()` body (the plan's code snippet already
  does this — no code change needed; documenting for clarity).
- **Files modified:** none (preserved the plan's intent verbatim)
- **Commit:** `2486a41`

## Threat Mitigation Map

| Threat ID | Mitigation Location | Test Coverage |
|-----------|--------------------|--------------|
| T-08-01 | `_validate_root` + `_validate_python` + `_await_init_ok` timeout | `test_connect_fails_gracefully_on_empty_root`, `test_connect_fails_gracefully_on_missing_root`, `test_connect_fails_gracefully_on_empty_python`, `test_connect_fails_gracefully_on_missing_python`, `test_connect_fails_on_error_init_response`, `test_connect_fails_on_worker_eof` |
| T-08-02 | `Path.resolve(strict=True)` + `wgp.py` marker + `is_file()` before Popen | `test_wan2gp_root_traversal_rejected`, `test_connect_fails_gracefully_on_missing_python` |
| T-08-03 | `sanitize_wan2gp_prompt` (called in `generate_clip`) + module-level regex | `test_sanitize_strips_control_chars`, `test_sanitize_preserves_tab_and_newline`, `test_sanitize_caps_length_at_200`, `test_sanitize_leaves_safe_text_unchanged`, `test_sanitize_handles_none_and_empty`, `test_generate_clip_sanitizes_prompt` |
| T-08-04 | list-form argv + `shell=False` (default) + no string interpolation | `test_popen_is_invoked_with_list_args` |

## Confirmation

- `pytest tests/agents/test_wan2gp_client.py -x` -> 22 passed in 1.84s
- `pytest tests/ -x` -> 158 passed in 4.83s (zero wan2gp install, zero GPU access)
- `python -c "from ytagent.agents.wan2gp_client import Wan2gpClient, Wan2gpUnavailable, sanitize_wan2gp_prompt"` exits 0
- `python -c "import py_compile; py_compile.compile('ytagent/agents/_wan2gp_worker.py', doraise=True)"` exits 0
- `grep -n "sys.path.insert\|from shared.api" ytagent/agents/wan2gp_client.py` -> 0 lines
- `grep -n "shell=True" ytagent/agents/wan2gp_client.py` -> 0 lines
- `grep -E "^(from|import) ytagent" ytagent/agents/_wan2gp_worker.py` -> 0 lines
- `.env.example` documents both `WAN2GP_ROOT` and `WAN2GP_PYTHON`
- `Wan2gpConfig` gains `python_path`, `connect_timeout_s`, `close_timeout_s` (additive, strict mode preserved)

## Handoff Note for 08-04

**Availability gate must also check `WAN2GP_PYTHON`.** The gate in `produce()` that
currently reads `os.getenv("WAN2GP_ROOT")` and `config.wan2gp.root_path` must now
also read `os.getenv("WAN2GP_PYTHON")` and `config.wan2gp.python_path`, and pass
both to `Wan2gpClient(root=..., python_path=..., ...)`. If either is empty/missing
the client's `connect()` raises `Wan2gpUnavailable` (fail-closed T-08-01) — the
gate should catch that and route to the existing Pillow fallback.

## Requirements Status

- **VIDG-01:** SATISFIED — `Wan2gpClient` manages connect/generate/close lifecycle
  with verified subprocess-based semantics and unit-tested failure modes.
- **CONF-02:** EXTENDED — `Wan2gpConfig` gains `python_path`, `connect_timeout_s`,
  `close_timeout_s` on top of the 08-02 base. Strict mode (`extra=forbid`) preserved.

## Known Stubs

None. All functionality is wired end-to-end behind the duck-typed consumer interface.
The `generate_clip` path depends on a real wan2gp install + GPU at runtime, but that
is the intended architecture and is gated by `connect()` (fail-closed -> Pillow).

## Threat Flags

None. No new attack surface beyond the four mitigated threats (T-08-01/02/03/04),
all of which are in the phase threat register and have test coverage.

## Self-Check: PASSED

- FOUND: ytagent/config/models.py (Wan2gpConfig.python_path, connect_timeout_s, close_timeout_s)
- FOUND: ytagent/agents/wan2gp_client.py (Wan2gpClient, Wan2gpUnavailable, sanitize_wan2gp_prompt)
- FOUND: ytagent/agents/_wan2gp_worker.py (main, init/run_task/close ops)
- FOUND: tests/agents/test_wan2gp_client.py (22 test functions)
- FOUND: .env.example (WAN2GP_ROOT, WAN2GP_PYTHON both documented)
- FOUND: commit 4f56f47 (Task 1)
- FOUND: commit 2486a41 (Task 2)
- FOUND: commit eaa9669 (Task 3)
- FOUND: commit fe821a8 (Task 4)
