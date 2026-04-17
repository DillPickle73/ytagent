# Phase 8: wan2gp Video Clip Integration — Research

**Researched:** 2026-04-16
**Domain:** wan2gp Python API, LTX-2 video generation, MoviePy 2.x clip concatenation, ProductionAgent rewrite
**Confidence:** MEDIUM (wan2gp Python API confirmed via live repo inspection; some parameter specifics ASSUMED due to no local wan2gp install available for live probe)

---

## Summary

Phase 8 rewrites ProductionAgent to call the wan2gp Python API (not Gradio client) for LTX-2 text-to-video generation. The existing Pillow-stills fallback is already fully implemented and tested at 1080x1920; Phase 8 must resize the target to 720x1280 and add the wan2gp path. The wan2gp Python API exposes `WanGPSession` with a `submit_task(settings: dict)` method that returns a `SessionJob`; results arrive as `GenerationResult.generated_files` (absolute file paths on disk). No HTTP server or Gradio client is needed — wan2gp runs in-process from the YTAgent Python environment, provided wan2gp is installed in the same venv or its `root` path points to a cloned repo.

**Primary recommendation:** Use `wan2gp.shared.api.init(root=WAN2GP_ROOT, output_dir=...) -> WanGPSession`, then `session.run_task(settings)` (synchronous) per clip. Detect availability by attempting the `init()` call; if `ImportError` or `ConnectionError`, fall back to the existing Pillow generator. Wrap the whole path behind a `Wan2gpClient` class to keep the duck-type contract identical from `produce()`'s perspective.

---

<phase_requirements>
## Phase Requirements

| ID | Description | Research Support |
|----|-------------|-----------------|
| VIDG-01 | wan2gp client wrapper manages session lifecycle (connect, generate, close) | `WanGPSession.init()` / `session.close()` API confirmed; `ensure_ready()` called on `init()`. Wrapper class needed. |
| VIDG-02 | ProductionAgent generates one ~10s LTX-2 video clip per script line via wan2gp | `submit_task` / `run_task` accepts `video_length=241` (241 frames @ 24fps ≈ 10s); `ltx2_distilled` model recommended for VRAM budget. |
| VIDG-03 | MoviePy concatenates video clips (replacing still-image compositing) with captions, SFX, CTA | Existing `concatenate_videoclips` + `VideoFileClip` path; captions and CTA overlay unchanged; only `_make_scene_moviepy_clip` replaced with `VideoFileClip(clip_path)`. |
| VIDG-04 | Pillow fallback still works when wan2gp is unavailable (preserving $0 dev mode) | Pillow generator `_generate_pillow_fallback` already exists and is tested; must resize output from 1080x1920 to 720x1280. |
| VIDG-05 | Video output at 720x1280 (9:16) portrait resolution | `resolution="720x1280"` is a supported literal in wan2gp; Pillow fallback `W,H = 720, 1280` change needed; MoviePy `CompositeVideoClip(size=(720,1280))`. |
| CONF-02 | Config model includes wan2gp settings (root_path, model_type, resolution, frames, steps) | New `Wan2gpConfig` Pydantic model in `config/models.py`; keys map to `WAN2GP_ROOT`, `WAN2GP_MODEL`, etc. |
</phase_requirements>

---

## Standard Stack

### Core

| Library | Version | Purpose | Why Standard |
|---------|---------|---------|--------------|
| wan2gp (deepbeepmeep/Wan2GP) | latest main | LTX-2 video generation | Project decision — local-first, $0 cost; mirrors Gemma 4 / LM Studio pattern |
| moviepy | >=2.2.1 (already installed) | Clip concatenation and compositing | Already in requirements.txt; v2.x API used throughout production.py |
| Pillow | >=10.0 (already installed) | Fallback still generation | Already in requirements.txt; `_generate_pillow_fallback` exists in production.py |
| ffmpeg | 7.x system | Video encoding backend for MoviePy | Already on PATH per CLAUDE.md constraint |

### Supporting

| Library | Version | Purpose | When to Use |
|---------|---------|---------|-------------|
| gradio_client | NOT USED | Gradio remote API | Out of scope — Gradio API officially broken per STATE.md decision |
| subprocess | stdlib | wan2gp server readiness probe (optional) | Only if session-per-call pattern requires probing; prefer in-process |

### Alternatives Considered

| Instead of | Could Use | Tradeoff |
|------------|-----------|----------|
| `wan2gp.shared.api` (in-process) | Gradio client via HTTP | Gradio API officially broken (STATE.md); not an option |
| `session.run_task()` (synchronous) | `session.submit_task()` (async) | `run_task` is simpler for sequential per-clip generation; use async only if concurrent clip generation is needed (not needed here) |
| `ltx2_distilled` model | `ltx2_19B`, `ltx2_22B` | distilled is 1-2 steps, VRAM-friendly; 19B/22B require more VRAM and steps; distilled is the right default |

**Installation:** wan2gp is not pip-installable; it is a cloned repo. The project imports it via `sys.path.insert(0, WAN2GP_ROOT)` before calling `from shared.api import init`. [VERIFIED: GitHub repo inspection — no setup.py that installs a top-level package to site-packages in a way that works without repo cloning]

---

## Architecture Patterns

### New File Layout

```
ytagent/
├── agents/
│   ├── production.py          # Rewrite: add Wan2gpClient, update produce(), resize to 720x1280
│   └── wan2gp_client.py       # NEW: Wan2gpClient wrapper (VIDG-01 session lifecycle)
├── config/
│   └── models.py              # Add Wan2gpConfig, add field to AppConfig
```

No new top-level directories needed. wan2gp lives outside the ytagent tree at `WAN2GP_ROOT`.

### Pattern 1: Wan2gpClient Wrapper (VIDG-01)

**What:** A thin class that manages session lifecycle and exposes `generate_clip(prompt, output_path, ...) -> Path`.

**When to use:** Called once per video production run; `connect()` before loop, `close()` after all clips.

```python
# Source: [VERIFIED: deepbeepmeep/Wan2GP shared/api.py via WebFetch 2026-04-16]
import sys
from pathlib import Path

class Wan2gpClient:
    def __init__(self, root: str, output_dir: str, model: str = "ltx2_distilled"):
        self._root = root
        self._output_dir = output_dir
        self._model = model
        self._session = None

    def connect(self) -> None:
        sys.path.insert(0, self._root)
        from shared.api import init  # wan2gp in-process import
        self._session = init(root=self._root, output_dir=self._output_dir)

    def generate_clip(
        self,
        prompt: str,
        output_path: Path,
        resolution: str = "720x1280",
        video_length: int = 241,   # 241 frames @ 24fps ≈ 10.0s
        num_inference_steps: int = 8,
        guidance_scale: float = 3.0,
        seed: int = -1,
    ) -> Path:
        settings = {
            "model": self._model,
            "prompt": prompt,
            "resolution": resolution,
            "video_length": video_length,
            "num_inference_steps": num_inference_steps,
            "guidance_scale": guidance_scale,
            "seed": seed,
        }
        result = self._session.run_task(settings)
        if not result.success or not result.generated_files:
            raise RuntimeError(f"wan2gp generation failed: {result.errors}")
        src = Path(result.generated_files[0])
        src.rename(output_path)  # move to deterministic path
        return output_path

    def close(self) -> None:
        if self._session is not None:
            self._session.close()
            self._session = None
```

### Pattern 2: Availability Detection + Fallback (VIDG-04)

**What:** Attempt `Wan2gpClient.connect()` in a `try/except`; on failure, set `_use_wan2gp = False` and route to existing Pillow fallback.

**When to use:** At the top of `produce()`.

```python
# Source: [ASSUMED — pattern consistent with LM Studio availability detection in base.py]
def _detect_wan2gp(self) -> bool:
    wan2gp_root = os.getenv("WAN2GP_ROOT", self.config.wan2gp.root_path)
    if not wan2gp_root or not Path(wan2gp_root).exists():
        logger.warning("[production] WAN2GP_ROOT not set or path missing — Pillow fallback")
        return False
    if not self.config.wan2gp.enabled:  # USE_AI_VIDEO=False gate
        logger.info("[production] wan2gp disabled via config — Pillow fallback")
        return False
    try:
        self._wan2gp = Wan2gpClient(
            root=wan2gp_root,
            output_dir=str(self._clip_dir),
            model=self.config.wan2gp.model_type,
        )
        self._wan2gp.connect()
        return True
    except Exception as e:
        logger.warning(f"[production] wan2gp unavailable: {e} — Pillow fallback")
        return False
```

### Pattern 3: Per-Clip Generation (VIDG-02)

**What:** For each script line, call `Wan2gpClient.generate_clip()` with a documentary-style prompt derived from the `b_roll` field.

```python
# Source: [ASSUMED — prompt format derived from existing _build_flux_prompt pattern]
def _build_wan2gp_prompt(self, b_roll_text: str) -> str:
    return (
        f"Cinematic documentary footage: {b_roll_text}. "
        "Photorealistic, slow camera movement, dramatic lighting, "
        "720x1280 portrait, high detail, no text overlays."
    )
```

### Pattern 4: VideoFileClip Integration (VIDG-03)

**What:** Replace `_make_scene_moviepy_clip` (which loaded a PNG as ImageClip) with `VideoFileClip` loading the wan2gp output MP4.

```python
# Source: [VERIFIED: MoviePy 2.x docs — VideoFileClip API unchanged from v1.x]
from moviepy import VideoFileClip

def _make_scene_moviepy_clip(self, scene_visual_dict: dict):
    if "video_path" in scene_visual_dict:
        return VideoFileClip(scene_visual_dict["video_path"])
    # Pillow fallback path — existing ImageClip code unchanged
    ...
```

### Pattern 5: Resolution Change (VIDG-05)

The current `CompositeVideoClip(size=(1080, 1920))` and Pillow `W, H = 1080, 1920` must become `(720, 1280)`. ffprobe validation bounds also change (duration 50-62s stays; resolution check added).

### Anti-Patterns to Avoid

- **Using gradio_client**: Gradio API is broken per STATE.md decision. All code must use `shared.api` in-process.
- **Single global WanGPSession across the process**: Each `produce()` call should connect + close cleanly. Phase 9 will manage VRAM handoff; Phase 8 just needs clean open/close.
- **Hardcoding `sys.path`**: The `wan2gp_root` must come from config/env so the system works without code changes when the path differs.
- **Re-encoding clips during concatenation**: Use `method="compose"` with `VideoFileClip` objects; do not re-encode intermediate files.
- **Assuming 24fps from wan2gp**: LTX-2 defaults to 24fps; verify via `ffprobe` after generation. If `force_fps` is needed, pass it in settings.

---

## Don't Hand-Roll

| Problem | Don't Build | Use Instead | Why |
|---------|-------------|-------------|-----|
| Session lifecycle and VRAM management | Custom CUDA context manager | `WanGPSession.close()` | wan2gp handles model unload and CUDA cleanup |
| Video clip concatenation | FFmpeg subprocess filter_complex | `moviepy.concatenate_videoclips()` | MoviePy 2.x handles codec negotiation, timestamp alignment |
| Caption word timing | Custom audio segmentation | Existing Whisper path (unchanged) | Already implemented and tested in Phase 4 |
| Prompt engineering for video | Free-form text | Documentary B-roll prompt template (see Pattern 3) | LTX-2 responds to cinematic direction language |
| MP4 re-encoding after concatenation | ffmpeg subprocess | `VideoFileClip.write_videofile(..., codec="libx264")` | MoviePy handles this; re-encoding via subprocess risks timestamp drift |

---

## Current ProductionAgent — Handoff Surface

All findings below are `[VERIFIED: ytagent/agents/production.py]`.

### File Location

`ytagent/agents/production.py` — 793 lines as of Phase 7 close.

### Public Interface

| Method | Inputs | Outputs |
|--------|--------|---------|
| `produce(video_id: int)` | DB video ID | `dict`: `audio_path, audio_duration, caption_count, video_path, video_duration, template_type, mock` |
| `make_scene_visual(b_roll_text, duration, scene_index, video_id, output_dir)` | scene params | `dict`: `image_path, template_type, duration` |
| `generate_audio(narration_text, output_path)` | text + path | `dict`: `path, duration, sample_rate` |
| `generate_captions(wav_path)` | WAV path | `list[dict]`: `word, start, end` |

### Current Fallback/Stills Path

`_generate_pillow_fallback(text, output_path, template_type) -> Path`
- Produces 1080x1920 PNG via Pillow draw calls (4 template types)
- **Must be resized to 720x1280** (change `W, H = 720, 1280` on line 316)
- Already fully tested in `tests/test_production.py` (`test_generate_pillow_fallback_creates_image`)

### Script-Line to Visual Mapping

`produce()` at line 538-549: iterates `lines` from script JSON, calls `make_scene_visual(line["b_roll"], scene_duration, i, video_id, scene_dir)`. Phase 8 replaces `make_scene_visual` to call wan2gp when available, or keep the Pillow path when not.

### Where Captions and SFX/CTA Are Composited

- **Captions:** `_make_caption_clips(word_timings)` — returns list of `TextClip` objects, unchanged in Phase 8.
- **SFX intro:** `_mix_audio(narration_path, sfx_path)` — unchanged.
- **CTA outro:** `_make_cta_overlay(cta_text, video_duration)` — unchanged.
- **Composite:** `CompositeVideoClip([video_with_audio] + caption_clips + [cta_clip], size=(1080, 1920))` — only `size` tuple changes to `(720, 1280)`.

### Current Output Size/Duration Assertions (lines 586-611)

```python
# VERIFIED: production.py:586-611
assert output_path.stat().st_size > 100_000  # ~100KB minimum
assert 50.0 <= duration <= 62.0              # ffprobe duration check
assert has_audio                              # audio stream must exist
```

Phase 8 adds a resolution check: `assert width == 720 and height == 1280`.

---

## Fallback Path Contract (VIDG-04, CONF-02)

### What Already Exists

`_generate_pillow_fallback` exists and produces PNG. `_make_scene_moviepy_clip` converts it to `ImageClip`. The full pipeline at $0 is working and tested.

### What Phase 8 Must Add

1. Resize Pillow output from 1080x1920 to 720x1280 (one line change: `W, H = 720, 1280` in `_generate_pillow_fallback`).
2. `CompositeVideoClip(size=(720, 1280))` in `produce()`.
3. `Wan2gpClient` wrapper in a new file `ytagent/agents/wan2gp_client.py`.
4. Detection logic in `produce()` that routes to wan2gp or Pillow.
5. `Wan2gpConfig` Pydantic model in `config/models.py` (CONF-02).

### Fallback Contract

The fallback must produce the **same output shape** as the wan2gp path:

| Property | Required Value |
|----------|---------------|
| Resolution | 720x1280 |
| Duration | ~10s per clip, total 50-62s |
| Format | MP4, H.264 video, AAC audio |
| Captions | same Whisper word timings overlaid |
| SFX | same `_mix_audio` path |
| CTA | same `_make_cta_overlay` |

### Availability Detection

Primary gate: `WAN2GP_ROOT` env var absent or path missing → Pillow.
Secondary gate: `config.wan2gp.enabled = False` (maps to `USE_AI_VIDEO=False`) → Pillow.
Tertiary gate: `Wan2gpClient.connect()` raises any exception → Pillow.
[ASSUMED: no HTTP health endpoint needed; in-process import either succeeds or raises]

### CONF-02: Config Plumbing

New `Wan2gpConfig` Pydantic model:

```python
# Source: [ASSUMED — consistent with AgentsConfig pattern in config/models.py]
class Wan2gpConfig(BaseModel):
    enabled: bool = False          # USE_AI_VIDEO equivalent; False = Pillow fallback
    root_path: str = ""            # Path to cloned wan2gp repo (WAN2GP_ROOT env override)
    model_type: str = "ltx2_distilled"
    resolution: str = "720x1280"
    video_length: int = 241        # frames; 241 @ 24fps = 10.04s
    num_inference_steps: int = 8   # distilled model default
    guidance_scale: float = 3.0    # LTX-2 19B/distilled default
    output_dir: str = ""           # if empty, use data/{channel_id}/renders/clips/
```

Add to `AppConfig`:
```python
wan2gp: Wan2gpConfig = Wan2gpConfig()
```

Env var precedence: `WAN2GP_ROOT` → `config.wan2gp.root_path` → empty string (triggers Pillow).

---

## wan2gp API — Interface Specification

### Protocol

**In-process Python import** — no HTTP server, no Gradio, no network calls. [VERIFIED: deepbeepmeep/Wan2GP shared/api.py, WebFetch 2026-04-16]

### Integration Point

```
sys.path.insert(0, WAN2GP_ROOT)
from shared.api import init
session = init(root=WAN2GP_ROOT, output_dir="/path/to/clips/")
```

The wan2gp repo must be cloned locally. `WAN2GP_ROOT` points to the cloned repo directory. [VERIFIED: GitHub repo — no pip-installable package, imports come from repo root via `shared/`]

### Request / Response Shape

**Submit:** `session.run_task(settings: dict) -> GenerationResult` (synchronous)
**Result:** `GenerationResult.generated_files: list[str]` — absolute file paths of output MP4(s)

### Key Settings Parameters

| Parameter | Type | Default | Notes |
|-----------|------|---------|-------|
| `model` | str | — | `"ltx2_distilled"` recommended; also `"ltx2_19B"`, `"ltx2_22B"` |
| `prompt` | str | — | Required; cinematic documentary style |
| `resolution` | str | `"1280x720"` | `"720x1280"` for portrait; must add to `resolutions.json` if not present |
| `video_length` | float | 241 | Frames; 241 @ 24fps ≈ 10s |
| `num_inference_steps` | float | 8 | Distilled model default; 40 for 19B |
| `guidance_scale` | float | 3.0 | LTX-2 default CFG |
| `seed` | float | -1 | -1 = random |
| `negative_prompt` | str | `""` | Supported; use to exclude watermarks/text |

[VERIFIED: wan2gp_api_and_gradio_docs.md lines 2462-2502 — Gradio UI parameter list matches Python API structure]
[ASSUMED: exact key names in `submit_task` settings dict are the same as Gradio parameter names — needs verification against `defaults/ltx2_distilled.json` in the cloned repo]

### Resolution: 720x1280 Portrait

`"720x1280"` is in the wan2gp resolution enum: `Literal['1024x1024', '1280x720', '720x1280', '1280x544', '544x1280', ...]`. [VERIFIED: wan2gp_api_and_gradio_docs.md line 629, 2462]

If running wan2gp for the first time with portrait, you may need to create `resolutions.json` in the wan2gp root with `["720x1280 (9:16, 720p)", "720x1280"]`. [VERIFIED: wan2gp Custom Resolutions Instructions.txt via WebFetch 2026-04-16]

### Output Files

Generated MP4s land in `output_dir` (passed to `init()`). `GenerationResult.generated_files[0]` is the absolute path. The file should be moved (not copied) to the deterministic clip path before the session is reused for the next clip. [VERIFIED: API source — `generated_files: list[str]`]

### Session Lifecycle

```
init(root, output_dir)  →  WanGPSession (model loaded into VRAM)
  per clip: run_task(settings)  →  GenerationResult
session.close()  →  VRAM released
```

`close()` releases model resources. `ensure_ready()` is called internally by `init()`. [VERIFIED: WebFetch shared/api.py 2026-04-16]

### VRAM Budget

- `ltx2_distilled`: 6-8GB VRAM minimum; runs on RTX 3060 8GB. [VERIFIED: GitHub README — "as low as 6 GB"]
- `ltx2_19B`: ~10-12GB recommended. [MEDIUM: multiple community reports]
- `ltx2_22B`: ~24GB (Dev variant); Distilled variant less. [VERIFIED: GitHub issue #1580]
- **For 720x1280 @ 241 frames**: expect 10-16GB depending on model; distilled is safest on consumer hardware.
- CPU fallback: **not supported**. wan2gp requires CUDA GPU. [ASSUMED: no CPU mode found in documentation or issues; if GPU absent, `connect()` will raise and trigger Pillow fallback]

---

## LTX-2 Generation Knobs

| Parameter | For 10s Portrait Clip | Notes |
|-----------|----------------------|-------|
| `model` | `"ltx2_distilled"` | 1-2 steps sufficient; fastest; best for per-clip production |
| `resolution` | `"720x1280"` | Native portrait; no upscaling needed |
| `video_length` | 241 | 241 frames ÷ 24fps = 10.04s |
| `num_inference_steps` | 8 | Default for distilled; 40 for 19B |
| `guidance_scale` | 3.0 | LTX-2 default; lower = more varied |
| `seed` | -1 | Random; or use `scene_index` for reproducibility |
| `negative_prompt` | `"text, watermark, logo, subtitle, blurry, low quality"` | Standard video negative |
| `fps` | 24 (default) | Do not override unless wan2gp outputs wrong fps |

[VERIFIED: wan2gp_api_and_gradio_docs.md lines 2482-2502 for defaults; lines 846 for "24 frames = 1s" ratio]
[ASSUMED: exact key names `"num_inference_steps"`, `"guidance_scale"` map directly to settings dict — to verify against `defaults/ltx2_distilled.json` file in cloned repo]

**Prompt conventions for LTX-2 documentary B-roll:**
- Start with scene description (no character names, no dialogue)
- Include camera movement: "slow pan", "static wide shot", "tracking shot"
- Include lighting: "dramatic lighting", "natural daylight"
- Include atmosphere: "cinematic", "photorealistic"
- Avoid: text in frame, faces (YouTube compliance), branding

[ASSUMED: based on general video diffusion model best practices and the project's existing `_build_flux_prompt` pattern]

---

## wan2gp Session / Process Lifecycle

### Starting the Server

wan2gp does **not** run as a server for the Python API path. `init()` loads the model **in-process** in the calling Python process. No subprocess launch, no port, no readiness probe. [VERIFIED: shared/api.py via WebFetch — `init()` returns a `WanGPSession`, no subprocess]

**Important implication:** wan2gp and YTAgent must share a Python environment OR wan2gp must be importable via `sys.path`. The wan2gp repo has its own `requirements.txt` with torch, transformers, etc. — these must be compatible with YTAgent's environment.

### Readiness Check

After `init()` returns without raising, the session is ready. `ensure_ready()` is called internally. The only readiness signal needed is "no exception was raised". [VERIFIED: shared/api.py — `init()` calls `.ensure_ready()`]

If GPU is not available: `RuntimeError` or `torch.cuda.OutOfMemoryError` will be raised during model load — catch these to trigger Pillow fallback.

### Clean Shutdown

`session.close()` releases model resources and frees VRAM. Call this in a `finally` block to prevent VRAM leaks. [VERIFIED: shared/api.py — `close()` method exists]

```python
# Source: [ASSUMED — standard Python resource management pattern]
wan2gp_client = None
try:
    wan2gp_client = Wan2gpClient(...)
    wan2gp_client.connect()
    # ... generate clips ...
finally:
    if wan2gp_client is not None:
        wan2gp_client.close()
```

### Retry / Timeout Policy

- `run_task()` is synchronous; it blocks until complete or error.
- For 10s clips at 720x1280 with distilled model: expect 30-90s generation time on RTX 3060/4060.
- No built-in timeout in `run_task()` — the caller must wrap with `threading.Timer` or `concurrent.futures` if a per-clip deadline is needed.
- Recommended: 180s timeout per clip; if exceeded, fall back to Pillow for that clip.
- Do not retry on `OutOfMemoryError` — reduce frames or use Pillow instead.

[ASSUMED: generation time estimates from community reports on wan2gp distilled at 720p]

---

## MoviePy 2.x Concatenation Contract

All facts below are [VERIFIED: production.py source — existing Phase 4 implementation using MoviePy 2.x].

### Concatenating N Clips

```python
# Source: [VERIFIED: production.py:554-555]
from moviepy import concatenate_videoclips, VideoFileClip

# For wan2gp clips (MP4 files):
scene_clips = [VideoFileClip(sv["video_path"]) for sv in scene_visuals]
video_base = concatenate_videoclips(scene_clips, method="compose")

# For Pillow fallback (PNG → ImageClip — existing code):
from moviepy import ImageClip
clip = ImageClip(np_array).with_duration(duration)
```

`method="compose"` handles clips of varying duration and codec without re-encoding until `write_videofile`.

### Caption Overlay

`_make_caption_clips(word_timings)` returns `TextClip` objects using `method="caption"` and Pillow backend. Unchanged in Phase 8 — Whisper timestamps are audio-derived and independent of whether visuals are stills or clips. [VERIFIED: production.py:638-673]

### SFX Intro + CTA Outro

`_mix_audio` and `_make_cta_overlay` are unchanged — they operate on the audio layer and final composite respectively. [VERIFIED: production.py:722-775]

### Final Write

```python
# Source: [VERIFIED: production.py:574-583]
final.write_videofile(
    str(output_path),
    fps=30,           # output fps; input clips may be 24fps — MoviePy resamples
    codec="libx264",
    audio_codec="aac",
    preset="ultrafast",
    logger=None,
)
final.close()
```

**Pitfall:** If wan2gp clips are 24fps and MoviePy writes at 30fps, resampling occurs. This is acceptable for Shorts. If pixel-perfect timing is critical, set `fps=24`.

**Size change:** `CompositeVideoClip(size=(720, 1280))` — this is the only change to the compositor call.

### Writing at Flask-Compatible Bitrate

The existing `preset="ultrafast"` with `libx264` produces files that Flask's byte-range serving handles correctly. No change needed — Flask serves any valid MP4.

---

## Common Pitfalls

### Pitfall 1: sys.path Pollution

**What goes wrong:** `sys.path.insert(0, WAN2GP_ROOT)` persists for the process lifetime. wan2gp modules may shadow YTAgent modules if names conflict.

**Why it happens:** wan2gp ships top-level packages (`shared/`, `models/`) that could collide.

**How to avoid:** Insert wan2gp root at position 0 only for the import, then remove immediately after:
```python
sys.path.insert(0, wan2gp_root)
try:
    from shared.api import init as wan2gp_init
finally:
    sys.path.remove(wan2gp_root)
```
Or use `importlib` with a custom finder.

**Warning signs:** `ModuleNotFoundError` for YTAgent modules after connecting wan2gp.

### Pitfall 2: resolution "720x1280" Not in Default Resolution List

**What goes wrong:** wan2gp refuses to generate at `"720x1280"` because portrait presets may not be in the default resolution list.

**Why it happens:** The web UI default is `"1280x720"` (landscape); portrait requires explicit registration.

**How to avoid:** Create `{WAN2GP_ROOT}/resolutions.json` containing `[["720x1280 (9:16, 720p)", "720x1280"]]` before the first call. The wrapper's `connect()` should write this file if absent.

**Warning signs:** ValueError or resolution rejection from `run_task()`.

### Pitfall 3: VRAM Not Released Between Clips

**What goes wrong:** Calling `init()` once per clip instead of once per video; each call loads the model, generating N copies of the model in VRAM.

**Why it happens:** Misunderstanding the session lifecycle — the session is reusable.

**How to avoid:** `init()` once at the start of `produce()`, call `run_task()` N times, `close()` once at the end.

### Pitfall 4: Pillow Fallback Still at 1080x1920

**What goes wrong:** The fallback runs but produces 1080x1920 images; `CompositeVideoClip(size=(720,1280))` then crops them, breaking the visual layout.

**Why it happens:** `W, H = 1080, 1920` in `_generate_pillow_fallback` must be changed to `720, 1280`.

**How to avoid:** Change the constant (one line). Add a test assertion: `assert img.size == (720, 1280)`.

### Pitfall 5: wan2gp Clip Duration Mismatch

**What goes wrong:** wan2gp generates clips at 241 frames but the internal clock rate differs; total video duration shifts outside 50-62s window.

**Why it happens:** `video_length=241` at 24fps = 10.04s; 5 clips = 50.2s. But if the model adds intro/transition frames, actual duration may vary.

**How to avoid:** Read actual clip duration via `ffprobe` after generation; adjust `scene_duration` calculation accordingly. The existing `ffprobe` call at line 592 provides the final video duration — just ensure the assertion range matches.

### Pitfall 6: Python Version Mismatch

**What goes wrong:** wan2gp requires Python 3.10.9 per INSTALLATION.md; YTAgent targets Python 3.11.

**Why it happens:** wan2gp Conda environment uses 3.10.9 as default.

**How to avoid:** Run both in Python 3.11 (wan2gp supports 3.10+ per its requirements; 3.10.9 is the Conda guide default, not a hard ceiling). Verify: `python -c "import shared.api"` from within the YTAgent venv with `WAN2GP_ROOT` on path.

### Pitfall 7: Settings Dict Key Names Unknown Until Runtime

**What goes wrong:** The `submit_task(settings)` key names must match wan2gp's internal schema. If the key is `"num_steps"` not `"num_inference_steps"`, the task silently uses defaults.

**Why it happens:** The authoritative schema is `defaults/ltx2_distilled.json` inside the cloned repo, which was not readable during this research session.

**How to avoid:** After cloning wan2gp, read `{WAN2GP_ROOT}/defaults/ltx2_distilled.json` and verify all key names before coding. The Wan2gpClient's `generate_clip()` should log the settings dict at DEBUG level so mismatches are visible.

**This is the highest-risk unknown in Phase 8 implementation.**

---

## Code Examples

### Wan2gpClient Integration in produce()

```python
# Source: [ASSUMED — assembled from verified API shape + existing produce() pattern]
def produce(self, video_id: int) -> dict:
    # ... existing script load, audio, captions ...

    # Detect wan2gp availability
    wan2gp_client = None
    use_wan2gp = self._detect_wan2gp()
    if use_wan2gp:
        wan2gp_client = Wan2gpClient(...)
        wan2gp_client.connect()

    try:
        scene_visuals = []
        for i, line in enumerate(lines):
            if use_wan2gp:
                clip_path = scene_dir / f"scene_{i}.mp4"
                wan2gp_client.generate_clip(
                    prompt=self._build_wan2gp_prompt(line["b_roll"]),
                    output_path=clip_path,
                )
                scene_visuals.append({
                    "video_path": str(clip_path),
                    "template_type": "ai_video",
                    "duration": self.config.wan2gp.video_length / 24.0,
                })
            else:
                sv = self.make_scene_visual(line["b_roll"], scene_duration, i, video_id, scene_dir)
                scene_visuals.append(sv)
    finally:
        if wan2gp_client is not None:
            wan2gp_client.close()

    # Existing assembly unchanged except size=(720, 1280)
    scene_clips = [self._make_scene_moviepy_clip(sv) for sv in scene_visuals]
    ...
    final = CompositeVideoClip([video_with_audio] + caption_clips + [cta_clip], size=(720, 1280))
```

### resolutions.json Writer

```python
# Source: [VERIFIED: Custom Resolutions Instructions.txt — format confirmed]
def _ensure_portrait_resolution(self, wan2gp_root: str) -> None:
    import json
    res_file = Path(wan2gp_root) / "resolutions.json"
    if not res_file.exists():
        res_file.write_text(json.dumps([["720x1280 (9:16, 720p)", "720x1280"]]))
        logger.info(f"[production] Created {res_file} with portrait resolution")
```

---

## State of the Art

| Old Approach | Current Approach | When Changed | Impact |
|--------------|------------------|--------------|--------|
| fal.ai Kling (cloud) | wan2gp LTX-2 (local) | v2.0 milestone decision | $0 cost, no API key, GPU required |
| FLUX.1 + Pillow stills | LTX-2 video clips | Phase 8 | Real motion video vs static images |
| 1080x1920 resolution | 720x1280 resolution | Phase 8 | LTX-2 native portrait format |
| Gradio API | Python in-process API | v2.0 decision | Gradio API is broken; Python API is stable |

**Deprecated/outdated:**
- `fal-client>=0.4.0` in requirements.txt: should be commented out or removed in Phase 8. [VERIFIED: requirements.txt line 47 — still present as "AI video generation (production mode)"]
- `_classify_template()` and the 4-template system: still needed for Pillow fallback path; not deprecated, just no longer the primary path.

---

## Environment Availability

| Dependency | Required By | Available | Version | Fallback |
|------------|------------|-----------|---------|----------|
| wan2gp (cloned repo) | VIDG-01, VIDG-02 | Unknown — not probed (no local install) | — | Pillow stills (VIDG-04) |
| CUDA GPU | wan2gp LTX-2 inference | Unknown | — | Pillow stills (VIDG-04) |
| ffmpeg | MoviePy encode | ASSUMED present | 7.x | None — required |
| Python 3.11 | YTAgent runtime | ASSUMED (per CLAUDE.md) | 3.11 | None |
| moviepy>=2.2.1 | VIDG-03 | VERIFIED (requirements.txt) | >=2.2.1 | None |
| Pillow>=10.0 | VIDG-04 | VERIFIED (requirements.txt) | >=10.0 | None |

**Missing dependencies with no fallback:**
- ffmpeg must be on PATH (assumed per CLAUDE.md; not re-probed)

**Missing dependencies with fallback:**
- wan2gp: if absent or GPU unavailable, Pillow fallback handles the full pipeline. VIDG-04 is the fallback.

**Note for planner:** The plan must include a Wave 0 task to check `{WAN2GP_ROOT}` exists and `python -c "import sys; sys.path.insert(0, WAN2GP_ROOT); from shared.api import init"` succeeds, before any video generation tasks run.

---

## Assumptions Log

| # | Claim | Section | Risk if Wrong |
|---|-------|---------|---------------|
| A1 | `submit_task(settings)` dict keys are the same as the Gradio parameter names in wan2gp_api_and_gradio_docs.md (e.g., `"num_inference_steps"`, `"guidance_scale"`, `"video_length"`) | wan2gp API, Code Examples | Generation silently uses wrong defaults; clips too short or poor quality |
| A2 | wan2gp runs in-process without GPU on Windows 11 by raising an exception cleanly (vs hanging) | Availability Detection | Fallback detection loop hangs if `init()` hangs rather than raises |
| A3 | LTX-2 distilled model runs on ≤8GB VRAM at 720x1280 / 241 frames | VRAM Budget | OOM errors on user's GPU; need to reduce `video_length` or resolution |
| A4 | `session.close()` fully releases CUDA context with no orphaned handles | Session Lifecycle | GPU VRAM leak between videos; OOM on second run |
| A5 | `"720x1280"` works as a settings dict value without needing resolutions.json pre-creation when using the Python API (not the Gradio UI) | Resolution section | ValueError from wan2gp if resolution not registered |
| A6 | Prompt format conventions for LTX-2 (cinematic documentary style) produce usable B-roll | LTX-2 Knobs | Poor quality clips; need prompt tuning before production use |
| A7 | wan2gp can be imported in the YTAgent venv (shared-venv architecture) | Environment Availability | ImportError or hard version conflict forces subprocess pivot |

**A7 STATUS: FALSIFIED (2026-04-16).** 08-01 Task 2 import probe produced verdict `version-conflict`: wan2gp pins `moviepy==1.0.3` while YTAgent requires `moviepy>=2.0` (incompatible rewrites). The wan2gp conda env at `C:\Users\antps\miniconda3\envs\wan2gp\python.exe` imports `shared.api` cleanly. **Architectural resolution: subprocess pivot** — `Wan2gpClient` spawns the wan2gp-env interpreter as a persistent worker and communicates via line-delimited JSON IPC. In-process `sys.path.insert` + `from shared.api import init` in any example below is OBSOLETE; see "Architectural Pivot Record" section and `08-VENV-COMPAT.md` for the verdict and `08-03-PLAN.md` for the subprocess implementation. A1 (settings dict keys) is retained — the key names are unchanged by the pivot because the worker re-serializes the same dict to `session.run_task()` on the wan2gp side.

**If A1 is wrong** (highest risk): read `defaults/ltx2_distilled.json` in the cloned repo and adjust key names. This is the first thing to do after cloning. (Status 2026-04-16: READ and recorded in `08-SETTINGS-SCHEMA.md` — `model` is an OBJECT literal, not a string; optional keys `resolution`, `guidance_scale`, `seed`, `negative_prompt` are absent from defaults but overridable.)

---

## Open Questions (RESOLVED BY WAVE 0 GATES)

1. **Exact settings dict key names** — RESOLVED: 08-01 Task 1 reads `{WAN2GP_ROOT}/defaults/ltx2_distilled.json` as a blocking decision checkpoint and records the canonical key names in `08-SETTINGS-SCHEMA.md` before Wave 1 proceeds.
   - What we know: `submit_task(settings: dict)` exists; Gradio UI param names are documented
   - What's unclear: Whether the Python API dict uses identical keys (e.g., `"video_length"` vs `"num_frames"`) or a different schema

2. **Python 3.11 compatibility** — SUPERSEDED by the subprocess pivot. The YTAgent parent runs on whatever Python YTAgent's venv provides (3.10-3.12 per CLAUDE.md); the wan2gp worker runs under `miniconda3/envs/wan2gp/python.exe` which matches wan2gp's own INSTALLATION.md target (3.10.9). Python-version mismatch between parent and worker is NOT a concern because IPC is JSON over stdin/stdout — no Python objects cross the process boundary.
   - Original concern: whether wan2gp works in YTAgent's 3.11 venv
   - Actual resolution: the question became moot when 08-01 Task 2 revealed a hard dependency-version conflict (not a Python-version conflict), driving the subprocess pivot where each side owns its own interpreter

3. **Generation time budget** — RESOLVED: accepted as runtime risk; 08-02 Task 1 adds `generation_timeout_s: int = 180` to `Wan2gpConfig` so per-clip budget is enforced at runtime, and 08-04 Task 3 (manual GPU smoke) measures real generation time on the user's hardware before the phase closes.
   - What we know: distilled model is "1-2 steps"; community reports 30-90s per clip
   - What's unclear: Generation time on the user's specific GPU for 241-frame 720x1280 clips

4. **wan2gp and YTAgent venv compatibility** — RESOLVED WITH PIVOT (2026-04-16): 08-01 Task 2 verdict `version-conflict` confirmed the two envs CANNOT coexist (moviepy 1.0.3 vs >=2.0 rewrite, plus numpy/transformers pins). The subprocess-integration pivot is the documented escalation path, now canonical in `08-03-PLAN.md`. `Wan2gpClient` spawns `$WAN2GP_PYTHON` as a persistent worker per video; a line-delimited JSON protocol (ops: `init`, `run_task`, `close`) carries settings and result metadata across the process boundary. Security mitigations T-08-01/02/03 unchanged; T-08-04 (argv injection) added.
   - What we know: wan2gp needs torch, transformers, and video-specific deps; YTAgent has its own torch install
   - Resolved: both envs stay isolated; integration is subprocess + JSON IPC. 08-VENV-COMPAT.md records the verified conflict table.

---

## Architectural Pivot Record

**Date:** 2026-04-16
**Trigger:** 08-01 Task 2 import probe (`A7` assumption gate)
**Original architecture:** in-process — `sys.path.insert(0, WAN2GP_ROOT)` + `from shared.api import init`
**New architecture:** subprocess — `subprocess.Popen([$WAN2GP_PYTHON, "-u", "_wan2gp_worker.py", ...])` with line-delimited JSON IPC

### Why the pivot

| Factor | In-process (original) | Subprocess (new) |
|--------|----------------------|------------------|
| MoviePy conflict | **Blocker:** wan2gp 1.0.3 vs YTAgent >=2.0 | Resolved: each env owns its pin |
| numpy/transformers pins | Coerces YTAgent to wan2gp's narrow window | Isolated |
| VRAM release (SC4) | Relies on `session.close()` + GC; risk of handles | Process exit is the strongest possible release |
| Module namespace pollution | `sys.path` mutation persists for YTAgent lifetime | None — worker is a separate process |
| Per-clip cost | One model load, many `run_task` calls | Same (worker is persistent, not per-clip) |
| Test isolation | mock `shared.api` | mock `subprocess.Popen` |
| New attack surface | None | T-08-04 (argv injection) — mitigated by list-form argv, `shell=False`, `.exe$` validation |

### What does NOT change

- Settings dict schema (A1) — same keys, same values, same `submit_task(settings) -> GenerationResult` semantics; only the transport changes
- The duck-typed consumer contract (`connect()` / `generate_clip(prompt, output_path)` / `close()`) — 08-04's integration code is unaffected (only the availability gate must additionally read `WAN2GP_PYTHON` env var)
- Resolution self-heal (Pitfall 2 / A5) — still the parent process's responsibility, executed under a validated `resolved_root` (T-08-02 safe) BEFORE worker spawn
- Fallback to Pillow when wan2gp unavailable — unchanged (VIDG-04)

### What DOES change

- New file: `ytagent/agents/_wan2gp_worker.py` runs under `$WAN2GP_PYTHON` (the conda env), reads JSON ops from stdin, writes JSON results to stdout, imports `shared.api` natively (no `sys.path` trick needed because the worker's CWD is set to `resolved_root` and PYTHONPATH is prepended in argv)
- New config field: `Wan2gpConfig.python_path: str` — validated against `.exe$` suffix on Windows
- New env var: `WAN2GP_PYTHON` — documented in `.env.example`, consumed by 08-04 availability gate
- New threat: T-08-04 (subprocess arg-injection) — added to phase threat model
- `model` field is now always constructed as an object literal by loading `{resolved_root}/defaults/{model_name}.json` at `connect()` time (per 08-01 SETTINGS-SCHEMA verdict); the in-process plan had assumed a string `"ltx2_distilled"` which the schema probe falsified

### Obsolete code patterns (do NOT reintroduce in 08-03+ work)

```python
# OBSOLETE — do not use in YTAgent parent process:
sys.path.insert(0, WAN2GP_ROOT)
from shared.api import init
session = init(root=WAN2GP_ROOT, output_dir="/path/to/clips/")
```

The only place `shared.api import` is valid is inside `_wan2gp_worker.py`, which runs under `$WAN2GP_PYTHON` where the import actually resolves.

---

## Validation Architecture

> This section seeds VALIDATION.md.

### Test Framework

| Property | Value |
|----------|-------|
| Framework | pytest 8.0+ |
| Config file | `pytest.ini` (exists — `testpaths = tests`, `pythonpath = .`) |
| Quick run command | `pytest tests/test_production.py -x` |
| Full suite command | `pytest tests/ -x` |

### Phase Requirements → Test Map

| Req ID | Behavior | Test Type | Automated Command | File Exists? |
|--------|----------|-----------|-------------------|-------------|
| VIDG-01 | Wan2gpClient connects and closes cleanly | unit (mock) | `pytest tests/agents/test_wan2gp_client.py -x` | No — Wave 0 |
| VIDG-01 | Wan2gpClient raises cleanly if WAN2GP_ROOT missing | unit | `pytest tests/agents/test_wan2gp_client.py::test_connect_fails_gracefully -x` | No — Wave 0 |
| VIDG-02 | `produce()` with wan2gp generates one MP4 per script line | integration (GPU required) | `pytest tests/integration/test_production_wan2gp.py -m integration -x` | No — Wave 0 |
| VIDG-03 | Concatenated video plays correctly (ffprobe validates) | integration | `pytest tests/integration/test_production_wan2gp.py::test_final_video_valid -x` | No — Wave 0 |
| VIDG-04 | Pillow fallback produces 720x1280 when wan2gp unavailable | unit | `pytest tests/test_production.py::test_generate_pillow_fallback_creates_image -x` | Yes — needs resize assertion update |
| VIDG-04 | Full produce() completes in mock mode at $0 | unit | `pytest tests/test_production.py::test_produce_mock_returns_fixture -x` | Yes — unchanged |
| VIDG-05 | Final video is 720x1280 (ffprobe) | integration | part of `test_final_video_valid` | No — Wave 0 |
| CONF-02 | Wan2gpConfig defaults parse correctly | unit | `pytest tests/config/test_wan2gp_config.py -x` | No — Wave 0 |

### Observable Signals per Success Criterion

**Success Criterion 1 (wan2gp path — one clip per script line, 720x1280):**
- Observable: `data/{channel_id}/renders/{slug}_scenes/scene_0.mp4` exists, ≥100KB, duration 9-11s
- Capture: `ffprobe -v quiet -show_format -print_format json scene_0.mp4` → `duration` in range
- Gap risk: wan2gp may produce clips at unexpected fps; add fps check in ffprobe probe

**Success Criterion 2 (Pillow fallback — $0, wan2gp unavailable):**
- Observable: `produce()` returns `mock=False` with valid `video_path`; `WAN2GP_ROOT` absent
- Capture: Set `WAN2GP_ROOT=""` in env; run `YTAGENT_MOCK=0 pytest tests/test_production.py::test_produce_pillow_fallback -x`
- Gap risk: Pillow fallback may still produce 1080x1920 if resize wasn't applied — explicitly assert `img.size == (720, 1280)` in the test

**Success Criterion 3 (final video plays in Flask UI with captions + SFX + CTA):**
- Observable: `ffprobe` on output MP4 shows: video stream 720x1280, audio stream present, duration 50-62s
- Capture: `ffprobe -v quiet -print_format json -show_streams -show_format {output_path}` → check `width=720, height=1280, has_audio=True, 50≤duration≤62`
- Gap risk: Caption TextClip y-position calibrated for 1920px height; at 1280px may be out of frame — test with pixel-level check or visual inspection

**Success Criterion 4 (wan2gp session closes cleanly — no leaked processes/GPU handles):**
- Observable: After `produce()` returns, `nvidia-smi` shows no orphaned CUDA contexts for YTAgent PID
- Capture: `subprocess.run(["nvidia-smi", "--query-compute-apps=pid,used_memory", "--format=csv"])` before and after; assert memory delta ≈ 0 after `session.close()`
- Gap risk: On Windows, `nvidia-smi` may not be on PATH — fall back to manual GPU memory check in test teardown

### Sampling Rate

- **Per task commit:** `pytest tests/test_production.py -x`
- **Per wave merge:** `pytest tests/ -x`
- **Phase gate:** Full suite green + integration test green (manual, requires GPU) before `/gsd-verify-work`

### Wave 0 Gaps

- [ ] `tests/agents/test_wan2gp_client.py` — covers VIDG-01 (connect/close lifecycle, graceful failure)
- [ ] `tests/integration/test_production_wan2gp.py` — covers VIDG-02, VIDG-03, VIDG-05 (GPU required; `@pytest.mark.integration`)
- [ ] `tests/config/test_wan2gp_config.py` — covers CONF-02 (Wan2gpConfig defaults and env override)
- [ ] Update `tests/test_production.py::test_generate_pillow_fallback_creates_image` — assert `img.size == (720, 1280)` instead of `(1080, 1920)`
- [ ] Existing production tests: all 130 must stay green after resolution change

---

## Security Domain

> `security_enforcement` not explicitly set to `false` in config.json — treating as enabled.

### Applicable ASVS Categories

| ASVS Category | Applies | Standard Control |
|---------------|---------|-----------------|
| V2 Authentication | No | No user auth in this phase |
| V3 Session Management | No | wan2gp session is local in-process |
| V4 Access Control | No | Local filesystem only |
| V5 Input Validation | Yes | B-roll text from LLM output → wan2gp prompt; sanitize for prompt injection patterns |
| V6 Cryptography | No | No encryption in this phase |

### Known Threat Patterns

| Pattern | STRIDE | Standard Mitigation |
|---------|--------|---------------------|
| LLM prompt injection via b_roll field | Tampering | Strip/escape special chars before wan2gp prompt; `b_roll_text[:200]` length cap |
| Path traversal in `WAN2GP_ROOT` env var | Tampering | `Path(wan2gp_root).resolve()` + validate it's a directory before `sys.path.insert` |
| Arbitrary code execution if `WAN2GP_ROOT` points to attacker-controlled code | Elevation | Document that `WAN2GP_ROOT` must point to the verified deepbeepmeep/Wan2GP repo; check `wgp.py` exists as a sanity check before import |

---

## Sources

### Primary (HIGH confidence)

- `ytagent/agents/production.py` (full file read) — existing ProductionAgent interface, fallback paths, MoviePy 2.x usage
- `wan2gp_api_and_gradio_docs.md` (targeted reads at lines 2310-2502, 13986-15600, 29920-30120) — parameter names, resolution enum, frame count formula (24fps)
- `deepbeepmeep/Wan2GP shared/api.py` (WebFetch 2026-04-16) — WanGPSession constructor, init(), submit_task(), GenerationResult shape
- `ytagent/config/models.py` (full file read) — existing Pydantic config pattern to replicate
- `tests/test_production.py` (full file read) — existing test patterns to follow

### Secondary (MEDIUM confidence)

- [DeepWiki: Wan2GP API Reference](https://deepwiki.com/deepbeepmeep/Wan2GP/13.2-api-reference-and-integration-patterns) — API methods, GenerationResult structure, LTX-2 model variants
- [DeepWiki: Wan2GP Python API](https://deepwiki.com/deepbeepmeep/Wan2GP/13-development-guide) — WanGPSession lifecycle
- [wan2gp CLI.md](https://github.com/deepbeepmeep/Wan2GP/blob/main/docs/CLI.md) — default port 7860, headless mode, `--process` flag
- [wan2gp Custom Resolutions Instructions.txt](https://github.com/deepbeepmeep/Wan2GP/blob/main/Custom%20Resolutions%20Instructions.txt) — resolutions.json format
- [wan2gp README](https://github.com/deepbeepmeep/Wan2GP) — VRAM "as low as 6GB" claim

### Tertiary (LOW confidence)

- Community reports (multiple GitHub issues, Medium posts) — VRAM estimates for LTX-2 19B vs 22B vs distilled
- [Wan2GP VRAM analysis](https://wavespeed.ai/blog/posts/blog-ltx-2-vram-requirements/) — 12GB vs 24GB reality check
- Generation time estimates — community reports, not benchmarked on user's hardware

---

## Metadata

**Confidence breakdown:**
- Standard stack: HIGH — wan2gp Python API shape confirmed via live repo WebFetch; MoviePy and Pillow confirmed in repo
- Architecture: MEDIUM — pattern is clear but settings dict key names are ASSUMED until `defaults/ltx2_distilled.json` is read
- Pitfalls: MEDIUM — most based on verified behavior plus community reports; A1 (settings keys) is the highest-risk unknown
- Validation: HIGH — test patterns follow existing Phase 4 patterns exactly

**Research date:** 2026-04-16
**Valid until:** 2026-05-16 (wan2gp is actively developed; check for API changes if planning starts after this date)
