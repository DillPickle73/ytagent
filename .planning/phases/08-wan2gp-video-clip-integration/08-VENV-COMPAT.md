# Phase 08 — Shared venv compatibility (VERIFIED)

Verified on: 2026-04-16
WAN2GP_ROOT: `C:\Users\antps\OneDrive\Desktop\Wan2GP`

## Tests run

### 1. YTAgent venv (system Python 3.10)

Command:
```bash
python -c "import sys; sys.path.insert(0, r'C:\\Users\\antps\\OneDrive\\Desktop\\Wan2GP'); from shared.api import init; print('OK', init.__module__)"
```

Result:
```
Traceback (most recent call last):
  File "<string>", line 1, in <module>
ModuleNotFoundError: No module named 'diffusers'
```

### 2. wan2gp conda env (miniconda3/envs/wan2gp)

Command:
```bash
/c/Users/antps/miniconda3/envs/wan2gp/python.exe -c "import sys; sys.path.insert(0, r'C:\\Users\\antps\\OneDrive\\Desktop\\Wan2GP'); from shared.api import init; print('OK', init.__module__)"
```

Result:
```
CONDA OK shared.api
```

## Dependency conflict analysis

wan2gp's `requirements.txt` (top of file):
```
mmgp==3.7.6
diffusers==0.36.0
transformers==4.54.0
tokenizers>=0.20.3
accelerate>=1.1.1
numpy==2.1.2
moviepy==1.0.3        # <-- conflicts with YTAgent's MoviePy>=2.0
speechbrain==1.0.3
pyannote.audio==3.3.2
openai-whisper==20250625
audio-separator==0.36.1
...
```

YTAgent `CLAUDE.md` tech stack requires `moviepy >=2.0` (v2.0 is a rewrite with breaking API changes). wan2gp pins `moviepy==1.0.3`. Merging wan2gp's requirements into the YTAgent venv would silently downgrade MoviePy and break YTAgent's production code in `ytagent/agents/production.py`.

This is a **hard version conflict** — not resolvable by adding single packages to YTAgent's `requirements.txt`.

## Verdict

- [ ] OK — in-process architecture confirmed; 08-03 proceeds as researched
- [ ] ImportError for missing dep {NAME} — add to requirements.txt in 08-02 Task 1 and retry
- [x] Version conflict — architectural halt; user decides subprocess pivot vs dep pinning

## Conflict summary

| Package  | YTAgent requires | wan2gp pins | Resolution |
|----------|------------------|-------------|------------|
| moviepy  | >=2.0            | ==1.0.3     | Incompatible APIs; cannot coexist in same venv |
| numpy    | latest (pillow)  | ==2.1.2     | Pin is not catastrophic but narrows upgrade path |
| transformers | (not pinned) | ==4.54.0    | Would pin YTAgent to a version of transformers too (no other use today, but future local-LLM work could conflict) |

## Recommendation: subprocess pivot

The wan2gp conda env at `C:\Users\antps\miniconda3\envs\wan2gp\python.exe` already has every
dependency resolved and imports `shared.api` cleanly. Instead of merging deps, `Wan2gpClient`
should spawn that Python as a subprocess and communicate via a narrow IPC surface (JSON stdin
+ MP4 file output, or CLI args + exit code).

### What this changes in the phase

- **08-02** (this phase): unaffected. Config surface + Pillow fallback are pure YTAgent-venv work.
- **08-03** (this phase): REWRITE needed. `Wan2gpClient` goes from in-process session lifecycle
  (`sys.path.insert + shared.api.init`) to subprocess invocation (`subprocess.run([WAN2GP_PY, ...])`).
  Security mitigations (T-08-01 fail-closed, T-08-02 path-traversal, T-08-03 prompt sanitization)
  still apply — sanitizer happens before the subprocess call.
- **08-04** (this phase): minor adjustment. The duck-typed interface
  (`connect() / generate_clip(prompt, output_path) / close()`) stays the same — only the
  implementation behind it changes. `produce()` is unaffected.
- **SC4 (no GPU leaks)**: strictly **better** with subprocess — process exit guarantees VRAM
  release. The `gpu_memory_baseline` fixture still applies as a smoke test.

## Phase status

Per the plan's acceptance criteria: "If Verdict is `version-conflict`, the orchestrator HALTS
the phase; do not proceed to Wave 1."

**HALT engaged. Awaiting user decision:**
1. Accept subprocess pivot → re-plan 08-03 (`/gsd-plan-phase 08 --replan-plan 08-03`)
2. Force dep pinning (downgrade MoviePy to 1.0.3, rewrite YTAgent video code for 1.x API) — NOT RECOMMENDED
3. Some other path the user wants to propose
