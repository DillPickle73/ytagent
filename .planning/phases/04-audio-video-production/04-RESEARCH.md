# Phase 4: Audio & Video Production - Research

**Researched:** 2026-03-27
**Domain:** TTS (Kokoro), Speech-to-Text (Whisper), Video Assembly (MoviePy 2.x), Image Generation (FLUX.1), Pillow compositing
**Confidence:** MEDIUM-HIGH (core libraries verified against official sources; some Windows-specific behaviour LOW confidence)

---

<user_constraints>
## User Constraints (from CONTEXT.md)

### Locked Decisions

- **D-01:** Deep authoritative male voice — single consistent Kokoro voice for channel brand identity. Think Coffeezilla/Cold Fusion narrator tone. Commanding, serious. Claude picks the best-fitting Kokoro preset (e.g., `am_adam`, `am_michael`).
- **D-02:** One voice always — no rotation. Builds brand recognition across all videos.
- **D-03:** Slightly fast, punchy pacing — target ~160-170 WPM. Matches Shorts energy and keeps viewers hooked.
- **D-04:** Word-by-word karaoke highlight — each word lights up as spoken, using Whisper's word-level timestamps. Top-performing Shorts style for 2025-2026.
- **D-05:** Bold white text with black stroke/shadow — maximum readability on any background. Clean, professional.
- **D-06:** Claude's Discretion: keyword emphasis — Claude decides whether to add accent-color highlighting for key words (numbers, names, emotional words). Can start uniform and add if straightforward.
- **D-07:** Center-bottom positioning above Shorts UI — captions placed at ~60-70% down the frame to avoid overlap with YouTube's like/comment/share buttons and description overlay.
- **D-08:** Keyword matching for B-roll → template mapping — parse B-roll direction text for keywords ("chart" → data viz, "aerial"/"establishing shot" → Ken Burns on still, "animation"/"text" → animated text on gradient). Deterministic, debuggable, no API cost.
- **D-09:** Claude's Discretion: template count — ship enough visual templates to satisfy VIDP-06 (no two consecutive videos use same visual template) without overbuilding. Minimum 3 core types from spec.
- **D-10:** Auto-generate FLUX.1 image prompts from B-roll directions — convert free-text B-roll descriptions into FLUX.1-schnell prompts automatically.
- **D-11:** Pillow-generated abstract visuals as FLUX.1 fallback — when no HuggingFace API key is set, generate gradient backgrounds with geometric shapes and topic-relevant text using Pillow.
- **D-12:** No visual intro — audio-only brand cue. A short (~0.5s) signature sound effect (whoosh/chime/bass hit) plays before narration starts.
- **D-13:** 2s intro time reallocated to content — effective video is ~57s content + 3s outro CTA overlay.
- **D-14:** Text overlay CTA on final scene — "Follow for more [niche]" text appears over the last visual for the final 3s. CTA text pulled from script JSON `cta_text` field.
- **D-15:** Bundle default royalty-free SFX — ship a default .wav in `ytagent/assets/intro_sfx.wav`. User can replace with their own file.

### Claude's Discretion
- Exact Kokoro voice preset selection (within "deep authoritative male" constraint)
- Keyword emphasis implementation for captions (D-06)
- Number and variety of visual templates (D-09, must satisfy VIDP-06)
- Keyword-to-template mapping rules (D-08 specifics)
- FLUX.1 prompt generation from B-roll text
- Pillow fallback visual design (color palettes, shapes, layouts)
- Audio validation thresholds (expected duration range for AUDO-03)
- Video validation specifics (exact file size minimums for VIDP-07)

### Deferred Ideas (OUT OF SCOPE)

None — discussion stayed within phase scope.
</user_constraints>

---

<phase_requirements>
## Phase Requirements

| ID | Description | Research Support |
|----|-------------|------------------|
| AUDO-01 | Kokoro TTS generates narration audio as WAV from script text with configurable voice | KPipeline API, voice presets, espeak-ng dependency documented |
| AUDO-02 | Whisper auto-transcribes generated audio for word-level caption timing | `word_timestamps=True` result format documented; word dict structure confirmed |
| AUDO-03 | Audio output validated (file exists, >0 bytes, duration within expected range) | soundfile.info() for duration check; validation thresholds scoped to ~50-60s |
| VIDP-01 | MoviePy assembles final video at 1080x1920 (9:16) syncing audio to visual timeline | CompositeVideoClip + concatenate_videoclips + write_videofile API verified |
| VIDP-02 | Captions from Whisper transcript rendered as bold, high-contrast, bottom-third text overlays | TextClip API verified (font, stroke_color, stroke_width, with_position); Pillow 12 compat fix in moviepy>=2.2.1 |
| VIDP-03 | Branded intro (2s) and outro with CTA (3s) added to every video | D-12/D-13 clarify: audio SFX only for intro; CTA is text overlay on final scene, not a separate clip |
| VIDP-04 | MoviePy-only fallback generates visuals: animated text on gradients, Ken Burns zoom-pan, data viz | ImageClip resize lambda (Ken Burns), ColorClip (gradient), TextClip overlay patterns documented |
| VIDP-05 | FLUX.1-schnell generates scene stills via HuggingFace free API for Ken Burns treatment | InferenceClient.text_to_image("black-forest-labs/FLUX.1-schnell") verified; returns PIL Image |
| VIDP-06 | Visual style varies per video (no two consecutive videos use same visual template) | Template-type tracking via DB or JSON log; same pattern as structure_log for hook diversity |
| VIDP-07 | Output video validated: file size > 0, duration 50-60 seconds, audio track present | ffprobe via subprocess or moviepy VideoFileClip probe; file stat for size |
| VIDP-08 | Video exports to data/renders/{topic_slug}.mp4 | filesystem.py ensure_channel_dirs() returns renders path; channel-namespaced per INFRA-15 |
</phase_requirements>

---

## Summary

Phase 4 builds a `ProductionAgent` that consumes a script JSON (from Phase 3) and produces a complete 9:16 Short video at $0. The pipeline has three sequential stages: (1) TTS via Kokoro generating a WAV narration file, (2) caption timing via Whisper word-level transcription, and (3) video assembly via MoviePy compositing audio, visual clips, and caption overlays.

The biggest implementation risk is the Windows environment setup. Kokoro requires `espeak-ng` installed as a system DLL with the `PHONEMIZER_ESPEAK_LIBRARY` env var pointing to the DLL path. Without this, every Kokoro call will fail. The agent must detect this missing dependency at startup and fall back to a pre-rendered fixture WAV in mock mode (consistent with Phase 1 D-07 auto-mock pattern).

A critical dependency version finding: `moviepy>=2.2.1` is required (not just `>=2.0`). MoviePy 2.0-2.2.0 have a breaking incompatibility with Pillow 12.x in `TextClip`. The project already has Pillow 12.1.1 installed. MoviePy 2.2.1 (released May 2025, issue #2421 closed June 2025) contains the fix. `requirements.txt` must pin `moviepy>=2.2.1`.

**Primary recommendation:** Install in Wave 0: `moviepy>=2.2.1 kokoro>=0.9.4 misaki[en] soundfile openai-whisper`. Install espeak-ng Windows MSI manually. Set `PHONEMIZER_ESPEAK_LIBRARY` in `.env`. Build ProductionAgent with graceful degradation: if espeak-ng absent → return WAV fixture; if HF_TOKEN absent → use Pillow fallback visuals.

---

## Project Constraints (from CLAUDE.md)

- Python 3.10.0 is installed (meets >=3.10, <3.13 for Kokoro)
- Windows 11 native — no Docker, no Linux paths
- `espeak-ng` must be installed from Windows MSI; set `PHONEMIZER_ESPEAK_LIBRARY=C:\Program Files\eSpeak NG\libespeak-ng.dll`
- `moviepy>=2.2.1` required (Pillow 12 fix); current requirements.txt says `moviepy>=2.0` — must update
- `TextClip` uses Pillow backend on Windows — do NOT use ImageMagick
- No GPU assumed — Whisper runs on CPU (acceptable for ≤60s audio)
- `node:sqlite` note is Node.js only — Python uses stdlib `sqlite3` (already the pattern)
- $0 dev mode: no fal.ai, no ElevenLabs, all production paths behind API key guards
- Video format: 1080x1920 (9:16), ≤60 seconds
- Script: ≤145 words narration (AUDO-01 contracts to this)
- BaseAgent auto-mock pattern (D-07) applies: if espeak-ng absent or ANTHROPIC_API_KEY absent → fixture

---

## Standard Stack

### Core
| Library | Version | Purpose | Why Standard |
|---------|---------|---------|--------------|
| kokoro | >=0.9.4 | TTS narration audio generation | Latest pip release (April 5 2025); 82M param open-weight model, zero cost, CPU-capable |
| misaki[en] | latest | English phonemization backend for Kokoro | Required dependency for `lang_code='a'` (American English) |
| soundfile | latest | Read/write WAV files, probe duration | Kokoro output uses 24000 Hz sample rate; `soundfile.info()` gives duration without loading |
| openai-whisper | >=20240930 | Word-level timestamps from generated audio | Official OpenAI package; `word_timestamps=True` gives per-word start/end in seconds |
| moviepy | >=2.2.1 | Video compositing and export | v2.2.1 fixes Pillow 12 TextClip breakage (issue #2421, closed June 2025) |
| Pillow | >=10.0 (installed: 12.1.1) | TextClip backend, fallback visual generation, thumbnail overlays | Already installed; compat confirmed with moviepy>=2.2.1 |
| huggingface-hub | >=0.20.0 (installed: 1.4.1) | FLUX.1-schnell image generation via HF Inference API | `InferenceClient.text_to_image()` returns PIL Image directly |

### Supporting
| Library | Version | Purpose | When to Use |
|---------|---------|---------|-------------|
| torch | 2.10.0 (installed) | Required by both Kokoro and Whisper | Already installed as CPU build |
| numpy | 2.2.6 (installed) | Array manipulation for audio/video frames | Used internally by moviepy and whisper |
| scipy | 1.15.3 (installed) | Audio processing utilities | Available if needed for audio normalization |

### System Dependencies (non-pip)
| Dependency | Required | Status | Install Action |
|------------|---------|--------|----------------|
| ffmpeg | VideoFileClip write, audio mux | INSTALLED (N-123273, 2026-03-08) | None — already on PATH |
| espeak-ng | Kokoro phonemization | NOT INSTALLED | Download MSI from github.com/espeak-ng/espeak-ng/releases; set PHONEMIZER_ESPEAK_LIBRARY |

### Installation (Wave 0 priority)
```bash
pip install "moviepy>=2.2.1" "kokoro>=0.9.4" "misaki[en]" soundfile "openai-whisper>=20240930"
# torch is already installed (2.10.0)
# huggingface-hub already installed (1.4.1)
# Pillow already installed (12.1.1)

# System: download espeak-ng MSI from https://github.com/espeak-ng/espeak-ng/releases
# Add to .env:
# PHONEMIZER_ESPEAK_LIBRARY=C:\Program Files\eSpeak NG\libespeak-ng.dll
```

Also update `requirements.txt`: change `moviepy>=2.0` to `moviepy>=2.2.1`.

---

## Architecture Patterns

### Recommended Project Structure
```
ytagent/
├── agents/
│   ├── production.py          # ProductionAgent — main entry point
│   └── fixtures/
│       ├── production_fixture.json    # Mock rendered video metadata
│       └── production_audio.wav       # 1s silent WAV for mock TTS output
├── assets/
│   └── intro_sfx.wav          # Default brand SFX (bundled royalty-free)
└── tools/
    └── filesystem.py          # ensure_channel_dirs() already has renders/

data/{channel_id}/
├── audio/                     # Intermediate: {topic_slug}_narration.wav
├── renders/                   # Final output: {topic_slug}.mp4
└── logs/production.log
```

Note: `audio/` subdirectory does not yet exist in `CHANNEL_SUBDIRS`. Add it to `filesystem.py`.

### Pattern 1: KPipeline TTS Generation
**What:** Use Kokoro's `KPipeline` with American English lang code, single voice, controllable speed
**When to use:** Generating narration from script narration text
```python
# Source: https://pypi.org/project/kokoro/ + https://huggingface.co/hexgrad/Kokoro-82M
import soundfile as sf
import numpy as np
from kokoro import KPipeline

pipeline = KPipeline(lang_code='a')  # 'a' = American English

def generate_tts(text: str, voice: str = 'am_michael', speed: float = 1.1) -> np.ndarray:
    """Returns audio samples at 24000 Hz sample rate."""
    chunks = []
    generator = pipeline(text, voice=voice, speed=speed, split_pattern=r'\n+')
    for _gs, _ps, audio in generator:
        chunks.append(audio)
    return np.concatenate(chunks) if len(chunks) > 1 else chunks[0]

# Save to WAV:
sf.write(output_path, audio_samples, 24000)
```

**Voice selection for D-01:** `am_michael` — deep, authoritative American male. Alternative: `am_adam` (slightly warmer). Research confirms both presets exist. Claude's discretion: pick `am_michael` as primary based on "Coffeezilla/Cold Fusion" tone description.

**Speed for D-03:** `speed=1.1` targets ~160-170 WPM from a natural ~150 WPM base. Validate against actual word counts after first generation.

### Pattern 2: Whisper Word-Level Timestamps
**What:** Transcribe the generated WAV to get per-word start/end times
**When to use:** After TTS generation, before video assembly
```python
# Source: https://github.com/openai/whisper
import whisper

model = whisper.load_model("base")  # ~1GB, fast on CPU for ≤60s audio
result = model.transcribe(str(wav_path), word_timestamps=True)

# Each segment has a "words" list:
# result["segments"][i]["words"] = [
#   {"word": " It", "start": 0.0, "end": 0.18, "probability": 0.97},
#   {"word": " costs", "start": 0.18, "end": 0.44, "probability": 0.99},
#   ...
# ]
word_timings = []
for seg in result["segments"]:
    for w in seg.get("words", []):
        word_timings.append({"word": w["word"].strip(), "start": w["start"], "end": w["end"]})
```

**Important:** Load the model once per agent instantiation, not per call. Model loading is ~3-5 seconds.

### Pattern 3: MoviePy 2.x TextClip (Karaoke Captions)
**What:** Render one TextClip per word, timed to Whisper timestamps, positioned at ~65% vertical
**When to use:** Building caption overlay layer
```python
# Source: https://zulko.github.io/moviepy/reference/reference/moviepy.video.VideoClip.TextClip.html
from moviepy import TextClip

def make_word_clip(word: str, duration: float, frame_w: int = 1080) -> TextClip:
    return (
        TextClip(
            text=word,
            font="Arial.ttf",        # Must be .ttf path on Windows; or None for Pillow default
            font_size=72,
            color="white",
            stroke_color="black",
            stroke_width=3,
            method="label",          # Auto-sizes to text
        )
        .with_duration(duration)
        .with_position(("center", 0.65), relative=True)
    )
```

**Pillow 12 / MoviePy >=2.2.1 note:** The `_multiline_spacing` error is fixed in moviepy>=2.2.1. With Pillow 12.1.1 already installed, the requirement is `moviepy>=2.2.1`.

**Font on Windows:** System fonts (e.g., `C:/Windows/Fonts/arialbd.ttf` for Arial Bold) can be used as absolute paths. If font is `None`, Pillow's built-in bitmap font is used — acceptable for large captions but not ideal. Recommend bundling a TTF in `ytagent/assets/`.

### Pattern 4: MoviePy 2.x Video Compositing
**What:** Assemble visual clips, audio, and caption overlays into final video
```python
# Source: https://zulko.github.io/moviepy/user_guide/compositing.html
from moviepy import (
    CompositeVideoClip, concatenate_videoclips, AudioFileClip,
    ColorClip, ImageClip
)

# Build per-scene visual clips (list of VideoClips)
scene_clips = [make_scene_clip(line, duration) for line, duration in scenes]

# Concatenate all scenes
video_base = concatenate_videoclips(scene_clips, method="compose")

# Add audio track
audio = AudioFileClip(str(wav_path))
video_with_audio = video_base.with_audio(audio)

# Add caption overlay clips (one TextClip per word)
caption_clips = [make_word_clip(w["word"], w["end"] - w["start"])
                     .with_start(w["start"]) for w in word_timings]

final = CompositeVideoClip([video_with_audio] + caption_clips)

# Export
final.write_videofile(
    str(output_path),
    fps=30,
    codec="libx264",
    audio_codec="aac",
    preset="ultrafast",      # Fast encoding; file size is acceptable for review
)
```

**Size:** Set `final.size = (1080, 1920)` or ensure all scene clips are that resolution.

### Pattern 5: Ken Burns Zoom-Pan (ImageClip)
**What:** Apply slow zoom-pan to a static still image over a clip's duration
```python
# Source: MoviePy docs + community pattern
from moviepy import ImageClip
import numpy as np
from PIL import Image

def make_ken_burns_clip(img_path: str, duration: float, zoom_from=1.0, zoom_to=1.2) -> ImageClip:
    """Slow zoom-in Ken Burns effect."""
    img = np.array(Image.open(img_path).resize((1080, 1920)))
    clip = ImageClip(img).with_duration(duration)

    def zoom(t):
        scale = zoom_from + (zoom_to - zoom_from) * (t / duration)
        new_w = int(1080 * scale)
        new_h = int(1920 * scale)
        resized = Image.fromarray(img).resize((new_w, new_h), Image.LANCZOS)
        # Crop center
        x = (new_w - 1080) // 2
        y = (new_h - 1920) // 2
        return np.array(resized)[y:y+1920, x:x+1080]

    return clip.image_transform(zoom)
```

**Note:** `image_transform` is the MoviePy 2.x API for frame-by-frame transforms. Verify this is the correct method name in 2.2.1 docs — LOW confidence on exact method name, confirm during Wave 0.

### Pattern 6: ColorClip Gradient Background
**What:** Pillow-generated gradient as background for animated text template
```python
from PIL import Image
import numpy as np
from moviepy import ImageClip

def make_gradient_clip(duration: float, color_top=(20, 20, 40), color_bottom=(60, 20, 80)) -> ImageClip:
    """Deep space gradient background."""
    img = Image.new("RGB", (1080, 1920))
    pixels = img.load()
    for y in range(1920):
        t = y / 1920
        r = int(color_top[0] + (color_bottom[0] - color_top[0]) * t)
        g = int(color_top[1] + (color_bottom[1] - color_top[1]) * t)
        b = int(color_top[2] + (color_bottom[2] - color_top[2]) * t)
        for x in range(1080):
            pixels[x, y] = (r, g, b)
    return ImageClip(np.array(img)).with_duration(duration)
```

### Pattern 7: FLUX.1-schnell Scene Still Generation
**What:** Generate a scene-relevant still for Ken Burns treatment when HF_TOKEN is available
```python
# Source: https://huggingface.co/docs/huggingface_hub/guides/inference
from huggingface_hub import InferenceClient
from PIL import Image

def generate_flux_still(prompt: str, hf_token: str) -> Image.Image:
    """Returns a PIL Image from FLUX.1-schnell. Returns None if API fails."""
    try:
        client = InferenceClient(api_key=hf_token)
        image = client.text_to_image(
            prompt=prompt,
            model="black-forest-labs/FLUX.1-schnell",
        )
        return image  # PIL Image, save with image.save(path)
    except Exception as e:
        logger.warning(f"FLUX.1 generation failed: {e}. Falling back to Pillow visual.")
        return None
```

**Free tier:** HuggingFace provides monthly free credits. FLUX.1-schnell is available on the free tier as of 2026. No subscription required — just a free HF account and API token.

### Pattern 8: Audio SFX Intro Overlay
**What:** Mix the 0.5s brand SFX with the narration audio before video assembly
```python
from moviepy import AudioFileClip, CompositeAudioClip

def mix_audio_with_sfx(narration_path: str, sfx_path: str) -> CompositeAudioClip:
    narration = AudioFileClip(str(narration_path))
    sfx = AudioFileClip(str(sfx_path)).with_duration(0.5)
    # SFX plays at t=0, narration plays at t=0 (overlapping start)
    return CompositeAudioClip([sfx, narration])
```

### Pattern 9: CTA Outro TextClip Overlay
**What:** Add CTA text overlay on the final 3 seconds of the last scene clip
Per D-14: use `cta_text` from script JSON. Apply as a TextClip with `with_start(video_duration - 3.0)`.

### Visual Template System (D-08, D-09)
Three template types map from B-roll keywords:

| Template Type | B-roll Keywords | Implementation |
|---------------|----------------|----------------|
| `gradient_text` | "text", "animation", "title", "words", "overlay", CTA section | ColorClip gradient + TextClip scene narration centered |
| `ken_burns` | "aerial", "establishing", "exterior", "wide", "landscape", "drone", "overhead" | FLUX.1 still (or Pillow fallback) + Ken Burns zoom-pan |
| `data_viz` | "chart", "graph", "data", "statistics", "numbers", "percentage", "growth" | Pillow-drawn bar/line chart with topic data or placeholder values |
| `abstract` | default/fallback | ColorClip with animated geometric shapes via Pillow |

**VIDP-06 compliance:** Track last video's template type in DB or a `visual_log` table (similar to `structure_log`). Rotate to a different template if consecutive. With 4 types, this is easily satisfied.

**Minimum implementation (D-09):** Ship all 4. `gradient_text` covers ~40% of scenes, `ken_burns` covers ~40%, `data_viz` covers ~15%, `abstract` is the catch-all.

### Anti-Patterns to Avoid
- **Loading Whisper model inside a loop:** Model load takes 3-5 seconds. Load once in `__init__` or as a module-level singleton.
- **Instantiating MoviePy clips without `.with_duration()`:** Clips without explicit duration fail during compositing.
- **Using `moviepy.editor` import path:** In MoviePy 2.x, import directly from `moviepy` — the `moviepy.editor` convenience module is removed.
- **Calling `write_videofile` with default codec on .mp4:** Always specify `codec="libx264"` and `audio_codec="aac"` for maximum compatibility.
- **Closing clips before compositing:** Do not call `.close()` on clips until after `write_videofile()` completes.
- **Using `resize()` method from MoviePy 1.x:** In 2.x, use `Resize(new_size=...)` as an effect or `image_transform`.

---

## Don't Hand-Roll

| Problem | Don't Build | Use Instead | Why |
|---------|-------------|-------------|-----|
| TTS phonemization | Custom phoneme lookup | Kokoro + espeak-ng | Handles English phoneme edge cases, contractions, abbreviations |
| WAV duration check | Parse WAV header manually | `soundfile.info(path).duration` | soundfile handles all WAV variants reliably |
| Video duration validation | Re-render to check | `VideoFileClip(path).duration` or `ffprobe` | Both give duration without re-encoding |
| Audio track presence check | Parse MP4 binary | `ffprobe -v quiet -print_format json -show_streams` | Reliable, handles all container formats |
| Word timestamp alignment | DTW or custom alignment | `whisper model.transcribe(..., word_timestamps=True)` | Built-in; sufficient accuracy for ≤60s audio |
| Gradient backgrounds | Raw pixel manipulation | Pillow `ImageDraw.rectangle` with linear interpolation | Already a dependency, much faster |
| Font rendering in video | Custom bitmap font | TextClip with TTF font path | MoviePy handles kerning, antialiasing |

**Key insight:** The hardest part of this phase is NOT the video assembly logic — it's the environment setup (espeak-ng DLL, torch, model downloads). The code is straightforward once dependencies are in place.

---

## Common Pitfalls

### Pitfall 1: espeak-ng DLL Not Found on Windows
**What goes wrong:** Kokoro import succeeds but TTS generation raises `RuntimeError: espeak not installed on your system` or phonemizer error.
**Why it happens:** espeak-ng must be installed as a Windows MSI AND the DLL path must be explicitly provided via env var. Adding `espeak-ng` to PATH is insufficient — the Python phonemizer needs the DLL path.
**How to avoid:** At ProductionAgent startup, check `os.getenv("PHONEMIZER_ESPEAK_LIBRARY")`. If absent, warn and set mock mode. Also verify the DLL file actually exists at that path.
**Warning signs:** `phonemizer.backend.espeak.espeak.EspeakBackend` error in logs.

### Pitfall 2: MoviePy 2.x Import Path Changed
**What goes wrong:** `from moviepy.editor import ...` raises `ModuleNotFoundError`.
**Why it happens:** `moviepy.editor` was removed in v2.0. All classes are now imported directly from `moviepy`.
**How to avoid:** Always use `from moviepy import VideoFileClip, ImageClip, TextClip, CompositeVideoClip, concatenate_videoclips, AudioFileClip, ColorClip`.
**Warning signs:** Any import error referencing `moviepy.editor`.

### Pitfall 3: Pillow 12 + MoviePy < 2.2.1 TextClip Crash
**What goes wrong:** `AttributeError: 'ImageDraw' object has no attribute '_multiline_spacing'` when creating any TextClip.
**Why it happens:** Pillow 12.x removed the `_multiline_spacing` internal method that older MoviePy used. The project already has Pillow 12.1.1 installed.
**How to avoid:** Pin `moviepy>=2.2.1` in requirements.txt (fix merged in issue #2421, closed June 2025).
**Warning signs:** TextClip instantiation crashes immediately.

### Pitfall 4: Whisper Model Download on First Run
**What goes wrong:** First call to `whisper.load_model("base")` triggers a ~140MB download. In a test environment without internet, this fails silently or hangs.
**Why it happens:** Whisper downloads models from OpenAI's CDN to `~/.cache/whisper/`.
**How to avoid:** Document in Wave 0 setup. In CI/mock mode, skip Whisper and use empty word timings. Pre-download the model once: `python -c "import whisper; whisper.load_model('base')"`.
**Warning signs:** Long pause on first run, ConnectionError.

### Pitfall 5: VideoClip Duration Mismatch Between Audio and Video
**What goes wrong:** Final video is either silent at the end or has video ending before audio (or vice versa), causing MoviePy to either error or produce a corrupted file.
**Why it happens:** Scene clip total duration is computed from Whisper timestamps, but narration audio duration may differ slightly from the sum of word timings.
**How to avoid:** Set the audio as the authoritative duration source. Use `video.with_duration(audio.duration)` for the base video clip before compositing. Caption clips that extend beyond audio end will auto-clip at video end.
**Warning signs:** `CompositeVideoClip` warning about clips extending past end.

### Pitfall 6: Kokoro Splits Long Text into Multiple Audio Chunks
**What goes wrong:** `KPipeline` generator yields multiple audio chunks for long text. Code that only takes `chunks[0]` silently truncates the narration.
**Why it happens:** KPipeline splits on sentence boundaries when `split_pattern` is set.
**How to avoid:** Always `np.concatenate(chunks)` — see Pattern 1 above. If `chunks` is empty (generation failure), raise an explicit error rather than indexing.
**Warning signs:** Short audio files (1-5 seconds) from a full script narration.

### Pitfall 7: Template Variety Log Not Consulted at Production Time
**What goes wrong:** VIDP-06 fails — two consecutive videos use the same visual template.
**Why it happens:** Template selection logic picks the "best" template for each B-roll keyword without checking the previous video's template type.
**How to avoid:** Store the last video's `template_type` in the `videos` table or a `visual_log` table. Before rendering, query the last completed video's template. If it matches, rotate to next type.
**Warning signs:** All videos have the same visual style.

### Pitfall 8: CTA Text Absent in Script Fixture
**What goes wrong:** Outro CTA overlay fails because `cta_text` field is missing or empty from some scripts.
**Why it happens:** Phase 3 ScriptAgent populates `cta_text`, but old fixtures or edge cases may omit it.
**How to avoid:** Default to a generic CTA if `cta_text` is empty: `"Follow for more"`.

---

## Code Examples

### Complete TTS + Validation Flow
```python
# Source: kokoro PyPI + soundfile docs
import soundfile as sf
import numpy as np
from pathlib import Path

def generate_and_validate_audio(
    narration: str,
    output_path: Path,
    voice: str = "am_michael",
    speed: float = 1.1,
) -> dict:
    """AUDO-01 + AUDO-03: Generate WAV and validate."""
    from kokoro import KPipeline
    pipeline = KPipeline(lang_code='a')

    chunks = []
    for _gs, _ps, audio in pipeline(narration, voice=voice, speed=speed):
        chunks.append(audio)
    if not chunks:
        raise RuntimeError("Kokoro returned no audio chunks")
    samples = np.concatenate(chunks) if len(chunks) > 1 else chunks[0]

    sf.write(str(output_path), samples, 24000)

    # Validate AUDO-03
    info = sf.info(str(output_path))
    assert output_path.stat().st_size > 0, "Audio file is empty"
    # Expected: ~50-60s for ≤145 words at 160-170 WPM
    assert 40.0 <= info.duration <= 70.0, f"Audio duration {info.duration:.1f}s out of range"

    return {"path": str(output_path), "duration": info.duration, "sample_rate": info.samplerate}
```

### Caption Clip Generator
```python
# Source: MoviePy 2.2.1 docs
from moviepy import TextClip

CAPTION_FONT = "C:/Windows/Fonts/arialbd.ttf"  # Arial Bold

def make_caption_clips(word_timings: list[dict]) -> list[TextClip]:
    """VIDP-02: One TextClip per word with karaoke timing."""
    clips = []
    for w in word_timings:
        duration = max(w["end"] - w["start"], 0.05)  # min 50ms
        clip = (
            TextClip(
                text=w["word"],
                font=CAPTION_FONT,
                font_size=72,
                color="white",
                stroke_color="black",
                stroke_width=3,
                method="label",
            )
            .with_duration(duration)
            .with_start(w["start"])
            .with_position(("center", 0.65), relative=True)
        )
        clips.append(clip)
    return clips
```

### Video Validation (VIDP-07)
```python
import subprocess, json
from pathlib import Path

def validate_video(path: Path) -> bool:
    """VIDP-07: file size, duration 50-60s, audio track present."""
    assert path.stat().st_size > 100_000, "Video file suspiciously small"

    probe = subprocess.run(
        ["ffprobe", "-v", "quiet", "-print_format", "json",
         "-show_streams", "-show_format", str(path)],
        capture_output=True, text=True, check=True
    )
    data = json.loads(probe.stdout)
    duration = float(data["format"]["duration"])
    assert 50.0 <= duration <= 62.0, f"Video duration {duration:.1f}s outside 50-62s window"

    has_audio = any(s["codec_type"] == "audio" for s in data.get("streams", []))
    assert has_audio, "No audio track in output video"
    return True
```

---

## State of the Art

| Old Approach | Current Approach | When Changed | Impact |
|--------------|------------------|--------------|--------|
| `from moviepy.editor import *` | `from moviepy import ...` | MoviePy 2.0 (2024) | All imports break if using old style |
| `clip.set_duration()` | `clip.with_duration()` | MoviePy 2.0 (2024) | Method renamed; old raises AttributeError |
| `clip.set_position()` | `clip.with_position()` | MoviePy 2.0 (2024) | Method renamed |
| `clip.set_start()` | `clip.with_start()` | MoviePy 2.0 (2024) | Method renamed |
| `clip.fl_image()` | `clip.image_transform()` | MoviePy 2.0 (2024) | Frame transform API changed |
| `clip.resize()` | `Resize(new_size=...)` effect | MoviePy 2.0 (2024) | Resize is now an effect, not a method |
| `TextClip(txt, fontsize=...)` | `TextClip(text=..., font_size=...)` | MoviePy 2.0 (2024) | Parameter names changed |
| MoviePy + Pillow 12 (any version) | MoviePy >=2.2.1 + Pillow 12 | June 2025 | TextClip crash fixed |
| Coqui TTS | Kokoro | 2024-2025 | Coqui archived/commercial; Kokoro is active open-source |

**Deprecated/outdated:**
- `moviepy.editor` module: removed in v2.0, all tutorials using it are stale
- `clip.set_*()` methods: all renamed to `clip.with_*()` fluent API in v2.0
- Coqui TTS: archived, do not use

---

## Open Questions

1. **`image_transform()` exact API in MoviePy 2.2.1**
   - What we know: `fl_image()` was the v1 method for per-frame transforms
   - What's unclear: The exact v2.x replacement method name — could be `image_transform`, `with_effects([...])`, or a custom `Effect` class
   - Recommendation: Wave 0 verification task — `python -c "from moviepy import ImageClip; help(ImageClip)"` to confirm method names

2. **Kokoro voice preset quality validation on Windows CPU**
   - What we know: `am_michael` and `am_adam` exist; audio at 24000 Hz sample rate
   - What's unclear: Whether am_michael or am_adam sounds better for "Coffeezilla" style on this specific hardware
   - Recommendation: Wave 0 task — generate 10-second sample from both voices, pick one as constant

3. **Whisper model cache location and first-run behaviour**
   - What we know: Models download to `~/.cache/whisper/` on first load
   - What's unclear: Whether the Windows dev environment has internet access during initial setup run
   - Recommendation: Wave 0 setup — pre-download model: `python -c "import whisper; whisper.load_model('base')"`

4. **Font path on Windows for TextClip**
   - What we know: `C:/Windows/Fonts/arialbd.ttf` is standard on Windows 11
   - What's unclear: Whether all deployment machines will have Arial Bold; if not, we need a bundled TTF
   - Recommendation: Bundle a free TTF (e.g., Roboto Bold from Google Fonts) in `ytagent/assets/fonts/`. Fall back to Pillow default if absent.

5. **`videos` table template_type column**
   - What we know: VIDP-06 requires no two consecutive videos to use the same template
   - What's unclear: Current `videos` table schema — no column for `template_type` exists yet
   - Recommendation: Add `template_type TEXT` column via ALTER TABLE in Phase 4 setup, or use a separate `visual_log` table mirroring `structure_log`

---

## Environment Availability

| Dependency | Required By | Available | Version | Fallback |
|------------|-------------|-----------|---------|----------|
| ffmpeg | Video encoding/muxing | YES | N-123273-2026-03-08 | — |
| Python | Runtime | YES | 3.10.0 | — |
| torch | Kokoro + Whisper | YES (pip) | 2.10.0 (CPU) | — |
| Pillow | TextClip + visuals | YES (pip) | 12.1.1 | — |
| huggingface-hub | FLUX.1 image gen | YES (pip) | 1.4.1 | Pillow fallback visuals |
| numpy | Audio/frame arrays | YES (pip) | 2.2.6 | — |
| loguru | Logging | YES (pip) | 0.7.3 | — |
| pydantic | Config models | YES (pip) | 2.12.5 | — |
| moviepy | Video assembly | NOT INSTALLED | — (need >=2.2.1) | Wave 0 install required |
| kokoro | TTS generation | NOT INSTALLED | — (need >=0.9.4) | WAV fixture in mock mode |
| misaki[en] | Kokoro phonemization | NOT INSTALLED | — | Part of kokoro install |
| soundfile | WAV I/O + duration | NOT INSTALLED | — | Part of kokoro install |
| openai-whisper | Word timestamps | NOT INSTALLED | — | Empty word timings in mock mode |
| espeak-ng (system) | Kokoro backend | NOT INSTALLED | — | Mock mode / fixture WAV |

**Missing dependencies with no fallback (block execution in production mode):**
- `moviepy>=2.2.1` — must install before any video generation
- `kokoro>=0.9.4` + `misaki[en]` + `soundfile` — must install for TTS
- `openai-whisper` — must install for captions
- `espeak-ng` Windows MSI — must install AND set `PHONEMIZER_ESPEAK_LIBRARY` in `.env`

**Missing dependencies with fallback (graceful degradation):**
- `espeak-ng` absent → mock mode returns fixture WAV (existing BaseAgent pattern)
- `HF_TOKEN` absent → Pillow fallback visuals (D-11)
- All packages absent + no API keys → fixture MP4 returned (mock mode)

---

## Validation Architecture

### Test Framework
| Property | Value |
|----------|-------|
| Framework | pytest 9.0.2 |
| Config file | `pytest.ini` (testpaths=tests, pythonpath=.) |
| Quick run command | `python -m pytest tests/agents/test_production.py -x -q` |
| Full suite command | `python -m pytest tests/ -q` |

### Phase Requirements → Test Map
| Req ID | Behavior | Test Type | Automated Command | File Exists? |
|--------|----------|-----------|-------------------|-------------|
| AUDO-01 | Kokoro TTS produces WAV from narration text | unit (mock) | `pytest tests/agents/test_production.py::test_tts_generates_wav -x` | No — Wave 0 |
| AUDO-02 | Whisper produces word-level timing | unit (mock) | `pytest tests/agents/test_production.py::test_whisper_word_timings -x` | No — Wave 0 |
| AUDO-03 | Audio validation rejects short/missing files | unit | `pytest tests/agents/test_production.py::test_audio_validation -x` | No — Wave 0 |
| VIDP-01 | MoviePy assembles correct dimensions | unit (fixture) | `pytest tests/agents/test_production.py::test_video_dimensions -x` | No — Wave 0 |
| VIDP-02 | Caption clips timed to word timestamps | unit | `pytest tests/agents/test_production.py::test_caption_clips -x` | No — Wave 0 |
| VIDP-03 | SFX audio present at t=0, CTA at last 3s | unit | `pytest tests/agents/test_production.py::test_intro_sfx_and_cta -x` | No — Wave 0 |
| VIDP-04 | All 3 fallback visual templates generate | unit | `pytest tests/agents/test_production.py::test_visual_templates -x` | No — Wave 0 |
| VIDP-05 | FLUX.1 stub returns image or falls back | unit (mock) | `pytest tests/agents/test_production.py::test_flux_fallback -x` | No — Wave 0 |
| VIDP-06 | Template variety: no two consecutive same | unit | `pytest tests/agents/test_production.py::test_template_variety -x` | No — Wave 0 |
| VIDP-07 | Video validation passes for valid MP4 | unit | `pytest tests/agents/test_production.py::test_video_validation -x` | No — Wave 0 |
| VIDP-08 | Output path is channel-namespaced renders/ | unit | `pytest tests/agents/test_production.py::test_output_path -x` | No — Wave 0 |

### Sampling Rate
- **Per task commit:** `python -m pytest tests/agents/test_production.py -x -q`
- **Per wave merge:** `python -m pytest tests/ -q`
- **Phase gate:** Full suite green before `/gsd:verify-work`

### Wave 0 Gaps
- [ ] `tests/agents/test_production.py` — covers all AUDO-* and VIDP-* requirements (new file)
- [ ] `ytagent/agents/fixtures/production_audio.wav` — 1-second silent WAV for mock TTS
- [ ] `ytagent/agents/fixtures/production_fixture.json` — mock produce() return value
- [ ] `ytagent/assets/intro_sfx.wav` — default brand SFX (royalty-free placeholder)
- [ ] `ytagent/assets/` directory creation
- [ ] pip installs: `moviepy>=2.2.1 kokoro>=0.9.4 "misaki[en]" soundfile "openai-whisper>=20240930"`
- [ ] `requirements.txt` update: `moviepy>=2.0` → `moviepy>=2.2.1`
- [ ] Pre-download Whisper base model: `python -c "import whisper; whisper.load_model('base')"`
- [ ] Verify `image_transform()` / frame-transform API name in MoviePy 2.2.1
- [ ] Add `template_type TEXT` column to `videos` table (or create `visual_log` table)
- [ ] Add `audio/` to `CHANNEL_SUBDIRS` in `filesystem.py`

---

## Sources

### Primary (HIGH confidence)
- [https://pypi.org/project/kokoro/](https://pypi.org/project/kokoro/) — version 0.9.4, KPipeline API, voice presets, Python 3.10-3.12 constraint
- [https://pypi.org/project/moviepy/](https://pypi.org/project/moviepy/) — version 2.2.1, breaking changes notice
- [https://zulko.github.io/moviepy/reference/reference/moviepy.video.VideoClip.TextClip.html](https://zulko.github.io/moviepy/reference/reference/moviepy.video.VideoClip.TextClip.html) — TextClip constructor parameters
- [https://zulko.github.io/moviepy/user_guide/compositing.html](https://zulko.github.io/moviepy/user_guide/compositing.html) — CompositeVideoClip, with_position, with_start, concatenate_videoclips
- [https://zulko.github.io/moviepy/user_guide/rendering.html](https://zulko.github.io/moviepy/user_guide/rendering.html) — write_videofile parameters
- [https://github.com/Zulko/moviepy/issues/2421](https://github.com/Zulko/moviepy/issues/2421) — Pillow 12 TextClip fix, closed June 2025
- [https://huggingface.co/hexgrad/Kokoro-82M](https://huggingface.co/hexgrad/Kokoro-82M) — KPipeline usage, voice IDs, sample rate 24000 Hz
- [https://huggingface.co/docs/huggingface_hub/guides/inference](https://huggingface.co/docs/huggingface_hub/guides/inference) — InferenceClient.text_to_image for FLUX.1-schnell

### Secondary (MEDIUM confidence)
- [https://github.com/openai/whisper/discussions/1855](https://github.com/openai/whisper/discussions/1855) — word_timestamps=True result structure: `{"word": str, "start": float, "end": float, "probability": float}`
- [https://github.com/openai/whisper/pull/869](https://github.com/openai/whisper/pull/869) — word-level timestamps PR
- [https://huggingface.co/hexgrad/Kokoro-82M/discussions/12](https://huggingface.co/hexgrad/Kokoro-82M/discussions/12) — espeak-ng Windows setup
- [https://github.com/erew123/alltalk_tts/wiki/Install-WINDOWS-Espeak-ng](https://github.com/erew123/alltalk_tts/wiki/Install-%E2%80%90-WINDOWS-%E2%80%90-Espeak%E2%80%90ng) — Windows MSI install steps, PHONEMIZER_ESPEAK_LIBRARY path

### Tertiary (LOW confidence — flag for validation)
- `image_transform()` as the MoviePy 2.x frame transform method name — must verify during Wave 0
- Kokoro voice quality ranking between `am_michael` and `am_adam` — subjective, validate by listening
- Whisper word timestamp accuracy for short audio — reported as imprecise; sufficient for Shorts captions

---

## Metadata

**Confidence breakdown:**
- Standard stack: HIGH — versions verified against official PyPI and HuggingFace sources
- Architecture: MEDIUM — MoviePy 2.x compositing patterns verified; Ken Burns frame-transform method name LOW
- Pitfalls: HIGH — espeak-ng and Pillow 12 issues verified against official issue trackers
- Environment: HIGH — direct system probing performed

**Research date:** 2026-03-27
**Valid until:** 2026-06-01 (MoviePy and Kokoro are moderately active; re-verify if >30 days before implementation)
