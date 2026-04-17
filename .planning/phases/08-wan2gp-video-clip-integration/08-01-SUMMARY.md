---
phase: 08-wan2gp-video-clip-integration
plan: 01
status: halt-with-decision
completed: 2026-04-16
requirements: [VIDG-01, VIDG-02]
---

# 08-01 SUMMARY — Wave 0 Compatibility Gates

## Outcome

Both compat gates completed in documented states. Task 3 scaffolding landed.
**Phase halts at Wave 0 per plan: Task 2 verdict is `version-conflict` which
blocks Wave 1 until the user decides the architectural pivot.**

## Task Results

### Task 1 — Settings schema gate (A1)
- **Verdict:** `keys-differ`
- **Doc:** `08-SETTINGS-SCHEMA.md`
- `ltx2_distilled.json` is a partial defaults file. `prompt`, `num_inference_steps`,
  `video_length` match RESEARCH assumptions. `model` is an object literal
  (not a string). `resolution`, `guidance_scale`, `seed`, `negative_prompt`
  are absent from the defaults file — they're optional overrides that wan2gp
  merges with internal defaults at `submit_task` time.
- **Blocker for 08-03:** Wan2gpClient must construct `settings["model"]` as the
  full object (or pass preset name "ltx2_distilled" and let wan2gp's resolver
  expand it — untested). Optional knobs become kwargs that are omitted from
  the dict when None.

### Task 2 — Shared-venv import gate (A7)
- **Verdict:** `version-conflict` → **HALT**
- **Doc:** `08-VENV-COMPAT.md`
- YTAgent venv import fails at `diffusers` — but dep-by-dep install is not
  the right fix because wan2gp pins `moviepy==1.0.3` while YTAgent requires
  `moviepy>=2.0` (v2.x is an incompatible rewrite).
- wan2gp's own conda env at `C:\Users\antps\miniconda3\envs\wan2gp` imports
  `shared.api` cleanly — it already has all deps resolved.
- **Recommendation:** subprocess pivot. Spawn wan2gp conda-env Python from
  Wan2gpClient. Strictly better for SC4 (VRAM leak tolerance) because
  process exit releases GPU memory deterministically.

### Task 3 — Integration test scaffolding
- **Status:** COMPLETE (commit `6df6dfc`)
- `tests/integration/__init__.py` created
- `gpu_memory_baseline` fixture added to `tests/conftest.py`
- `set_mock_mode` autouse fixture preserved
- `pytest tests/ --collect-only -q` still reports 130 tests (no regression)

## Adjustments Needed Before Wave 1 Can Proceed

### 08-02 (config + Pillow fallback)
**Unaffected.** 08-02 is pure YTAgent-venv work — Wan2gpConfig Pydantic model,
config.yaml defaults, .env.example docs, Pillow 720x1280 resize. Can proceed
as planned once the phase un-halts.

### 08-03 (Wan2gpClient)
**REWRITE required.** The plan's current design:
- `sys.path.insert(0, WAN2GP_ROOT)`
- `from shared.api import init`
- `session = init(root, output_dir)`
- `session.run_task(settings) -> GenerationResult`
- `session.close()`

Must become a subprocess wrapper:
- Locate wan2gp Python interpreter (config-driven, default `$WAN2GP_PYTHON`)
- Build a settings JSON and MP4 output path per clip
- `subprocess.run([wan2gp_python, "-c", runner_snippet], input=json.dumps(settings), ...)`
- Or a small `wan2gp_runner.py` helper that lives in the wan2gp env and gets
  imported by the subprocess entry point
- Security mitigations (T-08-01 fail-closed, T-08-02 path-traversal,
  T-08-03 prompt sanitization) still apply — all gate on the parent process
  before spawning

`files_modified` stays the same. The duck-typed consumer contract for 08-04
(`connect() / generate_clip(prompt, output_path) / close()`) is preserved —
only the implementation behind it changes.

### 08-04 (integration)
**Interface unchanged.** `produce()` still calls `client.connect()`,
`client.generate_clip(prompt, output_path)`, `client.close()`. The switch
to subprocess is invisible to the integration layer. One adjustment: add
`WAN2GP_PYTHON` to the env vars that must be set for AI-video mode (in
addition to `WAN2GP_ROOT`).

## Artifacts

- `.planning/phases/08-wan2gp-video-clip-integration/08-SETTINGS-SCHEMA.md` — commit `84faa59`
- `.planning/phases/08-wan2gp-video-clip-integration/08-VENV-COMPAT.md` — commit pending (this batch)
- `tests/integration/__init__.py` — commit `6df6dfc`
- `tests/conftest.py` (amended with fixture) — commit `6df6dfc`

## Next Step (user decision)

Plan halts per design. User picks one:

1. **Accept subprocess pivot** (recommended) — run `/gsd-plan-phase 08 --replan-plan 08-03`
   and also update this phase's `08-RESEARCH.md` assumption A7 to record the
   pivot. 08-02 and new 08-03 can then execute in Wave 1.
2. **Force dep pinning** — downgrade MoviePy project-wide to 1.0.3, port
   YTAgent production code to MoviePy 1.x API. Not recommended: costly,
   regressive, and still pulls 30+ ML deps into YTAgent's venv.
3. **Alternative** the user proposes.

Until a decision is recorded, the phase does not advance to Wave 1.
