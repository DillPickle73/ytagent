"""ProductionAgent: audio pipeline (Kokoro TTS + Whisper captions) and visual template system.

This module provides the building blocks for Plan 02 (video assembly). It handles:
- TTS narration generation via Kokoro (with espeak-ng detection and mock fallback)
- Whisper word-level caption timing from generated audio
- Visual template classification (4 types with VIDP-06 rotation enforcement)
- FLUX.1-schnell still generation via HuggingFace Inference API
- Pillow fallback visuals for $0 dev mode

All external library imports (kokoro, whisper, soundfile, huggingface_hub) are lazy
to avoid ImportError when optional deps are not installed.
"""

import os
import shutil
import sqlite3
from pathlib import Path

from loguru import logger

from ytagent.agents.base import BaseAgent
from ytagent.agents.wan2gp_client import (
    Wan2gpClient,
    Wan2gpUnavailable,
    sanitize_wan2gp_prompt,
)
from ytagent.config.models import AppConfig

# Visual template rotation order for VIDP-06 enforcement
TEMPLATE_ROTATION = ["gradient_text", "ken_burns", "data_viz", "abstract"]

# Keyword lists for B-roll text -> template classification (D-08)
_DATA_VIZ_KEYWORDS = frozenset(
    ["chart", "graph", "data", "statistics", "numbers", "percentage", "growth"]
)
_KEN_BURNS_KEYWORDS = frozenset(
    ["aerial", "establishing", "exterior", "wide", "landscape", "drone", "overhead"]
)
_GRADIENT_TEXT_KEYWORDS = frozenset(
    ["text", "animation", "title", "words", "overlay"]
)


class ProductionAgent(BaseAgent):
    """Generates TTS audio, Whisper captions, and visual scene assets for video assembly.

    Consumes script JSON (from ScriptAgent) and produces:
    - WAV narration file (Kokoro TTS or fixture in mock mode)
    - Word-level caption timing list (Whisper or mock in mock mode)
    - Scene visual images (FLUX.1 or Pillow fallback, 4 template types)

    Mock mode activates when:
    - YTAGENT_MOCK=1 is set (inherited from BaseAgent), OR
    - PHONEMIZER_ESPEAK_LIBRARY env var is absent/points to nonexistent DLL

    Plan 02 calls make_scene_visual() per script line and generate_audio() + generate_captions()
    once per video. _log_template_type() is called once per video after all scenes are generated.
    """

    name = "production"
    fixture_file = "production_fixture.json"
    prompt_version: str | None = None

    def __init__(
        self,
        conn: sqlite3.Connection,
        config: AppConfig,
        channel_id: str = "default",
    ):
        super().__init__(channel_id=channel_id)
        self.conn = conn
        self.config = config
        self._whisper_model = None  # Lazy-loaded singleton

    # ------------------------------------------------------------------
    # Audio pipeline
    # ------------------------------------------------------------------

    def generate_audio(self, narration_text: str, output_path: Path) -> dict:
        """Generate TTS narration WAV from script text (AUDO-01, AUDO-03).

        Falls back to fixture WAV when in mock mode or espeak-ng is not available.

        Args:
            narration_text: Full narration text to synthesize.
            output_path: Destination path for the output WAV file.

        Returns:
            dict with keys: path (str), duration (float), sample_rate (int).
        """
        output_path = Path(output_path)
        output_path.parent.mkdir(parents=True, exist_ok=True)

        # Check espeak-ng availability
        espeak_lib = os.getenv("PHONEMIZER_ESPEAK_LIBRARY", "")
        espeak_available = bool(espeak_lib) and Path(espeak_lib).exists()

        if self._mock or not espeak_available:
            if not espeak_available:
                logger.warning(
                    "[production] espeak-ng DLL not found "
                    f"(PHONEMIZER_ESPEAK_LIBRARY={espeak_lib!r}) -- using fixture audio"
                )
            fixture_wav = Path(__file__).parent / "fixtures" / "production_audio.wav"
            shutil.copy2(str(fixture_wav), str(output_path))
            logger.info(f"[production] Mock TTS: copied fixture to {output_path}")
            return {
                "path": str(output_path),
                "duration": 1.0,
                "sample_rate": 24000,
                "mock": True,
            }

        # Real Kokoro TTS path (lazy imports)
        import numpy as np
        import soundfile as sf
        from kokoro import KPipeline

        pipeline = KPipeline(lang_code="a")
        generator = pipeline(
            narration_text,
            voice=self.config.production.voice,
            speed=self.config.production.speed,
            split_pattern=r"\n+",
        )

        chunks = []
        for _graphemes, _phonemes, audio in generator:
            if audio is not None and len(audio) > 0:
                chunks.append(audio)

        if not chunks:
            raise RuntimeError("Kokoro returned no audio chunks")

        samples = np.concatenate(chunks)
        sf.write(str(output_path), samples, 24000)

        # AUDO-03: validate output
        assert output_path.exists(), f"TTS output not found: {output_path}"
        assert output_path.stat().st_size > 0, f"TTS output is empty: {output_path}"
        info = sf.info(str(output_path))
        if not (40.0 <= info.duration <= 70.0):
            logger.warning(
                f"[production] TTS duration {info.duration:.1f}s outside expected 40-70s range"
            )

        logger.info(f"[production] TTS generated: {info.duration:.1f}s at {output_path}")
        return {
            "path": str(output_path),
            "duration": info.duration,
            "sample_rate": 24000,
        }

    def generate_captions(self, wav_path: Path) -> list[dict]:
        """Generate word-level caption timing from a WAV file via Whisper (AUDO-02).

        Falls back to mock word dicts in mock mode.

        Args:
            wav_path: Path to the narration WAV file.

        Returns:
            List of dicts: [{"word": str, "start": float, "end": float}, ...]
        """
        if self._mock:
            logger.info("[production] Mock captions: returning 5 placeholder word timings")
            return [
                {"word": "Mock", "start": 0.0, "end": 0.5},
                {"word": "caption", "start": 0.5, "end": 1.0},
                {"word": "timing", "start": 1.0, "end": 1.5},
                {"word": "for", "start": 1.5, "end": 1.7},
                {"word": "testing", "start": 1.7, "end": 2.2},
            ]

        # Lazy-load Whisper singleton
        if self._whisper_model is None:
            import whisper
            self._whisper_model = whisper.load_model("base")

        result = self._whisper_model.transcribe(str(wav_path), word_timestamps=True)

        word_timings = []
        for segment in result.get("segments", []):
            for w in segment.get("words", []):
                word_timings.append({
                    "word": w["word"].strip(),
                    "start": w["start"],
                    "end": w["end"],
                })

        logger.info(
            f"[production] Captions generated: {len(word_timings)} words from {wav_path}"
        )
        return word_timings

    # ------------------------------------------------------------------
    # Visual log DB helpers (VIDP-06)
    # ------------------------------------------------------------------

    def _get_last_template_type(self, channel_id: str) -> str | None:
        """Return the most recent template_type used for this channel, or None."""
        row = self.conn.execute(
            "SELECT template_type FROM visual_log WHERE channel_id=? ORDER BY ts DESC, id DESC LIMIT 1",
            (channel_id,),
        ).fetchone()
        if row is None:
            return None
        return row[0]

    def _log_template_type(self, video_id: int | None, template_type: str) -> None:
        """Insert a visual_log entry for this video's template type."""
        self.conn.execute(
            "INSERT INTO visual_log (channel_id, video_id, template_type) VALUES (?, ?, ?)",
            (self.channel_id, video_id, template_type),
        )
        self.conn.commit()
        logger.info(
            f"[production] Logged template_type={template_type!r} for video_id={video_id}"
        )

    # ------------------------------------------------------------------
    # Visual template classification (D-08, VIDP-06)
    # ------------------------------------------------------------------

    def _classify_template(self, b_roll_text: str, last_template: str | None) -> str:
        """Classify B-roll description into a visual template type (D-08).

        Performs keyword matching, then rotates away from last_template to
        enforce VIDP-06 (no two consecutive videos use the same template).

        Args:
            b_roll_text: Free-text B-roll direction from script JSON.
            last_template: Template type used in the previous video, or None.

        Returns:
            One of: "gradient_text", "ken_burns", "data_viz", "abstract".
        """
        text_lower = b_roll_text.lower()
        words = set(text_lower.split())

        if words & _DATA_VIZ_KEYWORDS:
            selected = "data_viz"
        elif words & _KEN_BURNS_KEYWORDS:
            selected = "ken_burns"
        elif words & _GRADIENT_TEXT_KEYWORDS:
            selected = "gradient_text"
        else:
            selected = "abstract"

        # VIDP-06: rotate if same as last template
        if selected == last_template:
            idx = TEMPLATE_ROTATION.index(selected)
            selected = TEMPLATE_ROTATION[(idx + 1) % len(TEMPLATE_ROTATION)]
            logger.info(
                f"[production] VIDP-06 rotation: same as last ({last_template!r}), "
                f"using {selected!r} instead"
            )

        return selected

    # ------------------------------------------------------------------
    # FLUX.1 still generation (VIDP-05)
    # ------------------------------------------------------------------

    def _build_flux_prompt(self, b_roll_text: str) -> str:
        """Convert B-roll free-text into a FLUX.1-schnell image prompt (D-10)."""
        return (
            f"Cinematic still for documentary short: {b_roll_text}. "
            "Photorealistic, 9:16 vertical format, dramatic lighting, high detail."
        )

    # ------------------------------------------------------------------
    # wan2gp integration (Phase 8, VIDG-01/02)
    # ------------------------------------------------------------------

    def _build_wan2gp_prompt(self, b_roll_text: str) -> str:
        """Build an LTX-2 documentary-style prompt from B-roll text (T-08-03 sanitized)."""
        safe = sanitize_wan2gp_prompt(b_roll_text)
        return sanitize_wan2gp_prompt(
            f"Cinematic documentary footage: {safe}. "
            "Photorealistic, slow camera movement, dramatic lighting, "
            "720x1280 portrait, high detail, no text overlays."
        )

    def _detect_wan2gp(self, scene_dir: Path) -> Wan2gpClient | None:
        """Return a connected Wan2gpClient if wan2gp is available, else None.

        Precedence:
          1. ``USE_AI_VIDEO`` env: "1"/"true"/"yes" forces enabled; "0"/"false"/"no"
             forces disabled; unset defers to ``config.wan2gp.enabled``.
          2. ``WAN2GP_ROOT`` env overrides ``config.wan2gp.root_path``.
          3. ``WAN2GP_PYTHON`` env overrides ``config.wan2gp.python_path``.
          4. On any connect() failure, log a warning and return None (Pillow fallback).
        """
        use_ai_env = os.getenv("USE_AI_VIDEO", "").lower()
        if use_ai_env in ("0", "false", "no"):
            logger.info("[production] USE_AI_VIDEO=0 -- forcing Pillow fallback")
            return None
        force_enable = use_ai_env in ("1", "true", "yes")
        if not force_enable and not self.config.wan2gp.enabled:
            logger.info("[production] wan2gp disabled in config -- Pillow fallback")
            return None

        wan2gp_root = os.getenv("WAN2GP_ROOT") or self.config.wan2gp.root_path
        if not wan2gp_root:
            logger.info("[production] WAN2GP_ROOT unset -- Pillow fallback")
            return None

        wan2gp_python = os.getenv("WAN2GP_PYTHON") or self.config.wan2gp.python_path
        if not wan2gp_python:
            logger.info("[production] WAN2GP_PYTHON unset -- Pillow fallback")
            return None

        client = Wan2gpClient(
            root=wan2gp_root,
            output_dir=str(scene_dir),
            model=self.config.wan2gp.model_type,
            resolution=self.config.wan2gp.resolution,
            video_length=self.config.wan2gp.video_length,
            num_inference_steps=self.config.wan2gp.num_inference_steps,
            guidance_scale=self.config.wan2gp.guidance_scale,
            seed=self.config.wan2gp.seed,
            negative_prompt=self.config.wan2gp.negative_prompt,
            generation_timeout_s=self.config.wan2gp.generation_timeout_s,
            connect_timeout_s=self.config.wan2gp.connect_timeout_s,
            close_timeout_s=self.config.wan2gp.close_timeout_s,
            python_path=wan2gp_python,
        )
        try:
            client.connect()
        except Wan2gpUnavailable as e:
            logger.warning(f"[production] wan2gp unavailable: {e} -- Pillow fallback")
            return None
        return client

    def _generate_flux_still(self, prompt: str, output_path: Path) -> Path | None:
        """Generate a still image via FLUX.1-schnell HuggingFace API (VIDP-05).

        Returns output_path on success, or None if HF_TOKEN is absent or call fails.
        """
        token = os.getenv(self.config.production.hf_token_env)
        if not token:
            return None

        try:
            from huggingface_hub import InferenceClient
            client = InferenceClient(api_key=token)
            image = client.text_to_image(
                prompt=prompt,
                model="black-forest-labs/FLUX.1-schnell",
            )
            output_path.parent.mkdir(parents=True, exist_ok=True)
            image.save(str(output_path))
            logger.info(f"[production] FLUX.1 still generated: {output_path}")
            return output_path
        except Exception as e:
            logger.warning(f"[production] FLUX.1 generation failed: {e} -- falling back to Pillow")
            return None

    # ------------------------------------------------------------------
    # Pillow fallback visuals (D-11, VIDP-04)
    # ------------------------------------------------------------------

    def _generate_pillow_fallback(
        self,
        text: str,
        output_path: Path,
        template_type: str,
    ) -> Path:
        """Generate a 720x1280 scene visual using Pillow (VIDP-04, D-11, VIDG-05).

        Creates a template-appropriate image using gradients, shapes, and text.
        Used when FLUX.1 is unavailable (no HF_TOKEN) or as the primary
        fallback for non-ken_burns templates.

        Args:
            text: Short text snippet to render (topic or narration excerpt).
            output_path: Destination PNG path.
            template_type: One of "gradient_text", "ken_burns", "data_viz", "abstract".

        Returns:
            output_path as a Path object.
        """
        from PIL import Image, ImageDraw, ImageFont

        W, H = 720, 1280   # VIDG-05: LTX-2 native portrait; was 1080x1920 pre-Phase-8
        img = Image.new("RGB", (W, H), (0, 0, 0))
        draw = ImageDraw.Draw(img)

        if template_type == "gradient_text":
            # Vertical gradient: dark blue top -> dark purple bottom
            top_color = (20, 20, 60)
            bot_color = (60, 20, 80)
            for y in range(H):
                t = y / H
                r = int(top_color[0] + t * (bot_color[0] - top_color[0]))
                g = int(top_color[1] + t * (bot_color[1] - top_color[1]))
                b = int(top_color[2] + t * (bot_color[2] - top_color[2]))
                draw.line([(0, y), (W, y)], fill=(r, g, b))
            # Centered text
            font = self._load_font(self.config.production.caption_font_size + 8)
            self._draw_centered_text(draw, text[:60], font, W, H, fill=(255, 255, 255))

        elif template_type == "ken_burns":
            # Abstract landscape: horizontal gradient with geometric shapes
            top_color = (10, 40, 30)
            bot_color = (20, 60, 50)
            for y in range(H):
                t = y / H
                r = int(top_color[0] + t * (bot_color[0] - top_color[0]))
                g = int(top_color[1] + t * (bot_color[1] - top_color[1]))
                b = int(top_color[2] + t * (bot_color[2] - top_color[2]))
                draw.line([(0, y), (W, y)], fill=(r, g, b))
            # Geometric horizon shapes
            draw.ellipse([(200, 800), (880, 1200)], fill=(15, 80, 55))
            draw.ellipse([(100, 900), (600, 1300)], fill=(10, 60, 40))
            draw.line([(0, 1400), (W, 1400)], fill=(50, 150, 100), width=4)

        elif template_type == "data_viz":
            # Dark background with mock bar chart
            draw.rectangle([(0, 0), (W, H)], fill=(15, 15, 25))
            bar_colors = [
                (80, 120, 200),
                (100, 180, 120),
                (200, 100, 80),
                (180, 160, 60),
                (120, 80, 200),
            ]
            bar_labels = ["Q1", "Q2", "Q3", "Q4", "Q5"]
            bar_widths = [0.45, 0.65, 0.80, 0.55, 0.70]
            bar_h = 140
            margin_x = 120
            gap = 50
            start_y = 400
            font_sm = self._load_font(48)
            for i, (color, label, width_ratio) in enumerate(
                zip(bar_colors, bar_labels, bar_widths)
            ):
                x0 = margin_x
                y0 = start_y + i * (bar_h + gap)
                x1 = x0 + int((W - 2 * margin_x) * width_ratio)
                y1 = y0 + bar_h
                draw.rectangle([(x0, y0), (x1, y1)], fill=color)
                draw.text((x0 - 10, y0 + bar_h // 4), label, font=font_sm, fill=(200, 200, 200), anchor="rm")

        else:  # abstract
            # Random-looking geometric shapes on dark gradient
            top_color = (40, 10, 40)
            bot_color = (10, 10, 50)
            for y in range(H):
                t = y / H
                r = int(top_color[0] + t * (bot_color[0] - top_color[0]))
                g = int(top_color[1] + t * (bot_color[1] - top_color[1]))
                b = int(top_color[2] + t * (bot_color[2] - top_color[2]))
                draw.line([(0, y), (W, y)], fill=(r, g, b))
            # Geometric shapes
            draw.ellipse([(150, 300), (650, 800)], outline=(120, 60, 180), width=6)
            draw.ellipse([(400, 900), (950, 1400)], outline=(80, 40, 160), width=4)
            draw.polygon(
                [(540, 500), (200, 1200), (880, 1200)],
                outline=(160, 80, 200),
                width=3,
            )

        output_path.parent.mkdir(parents=True, exist_ok=True)
        img.save(str(output_path), "PNG")
        logger.info(f"[production] Pillow fallback generated: {template_type!r} at {output_path}")
        return output_path

    # ------------------------------------------------------------------
    # Main scene visual orchestration (VIDP-04, VIDP-05, VIDP-06)
    # ------------------------------------------------------------------

    def make_scene_visual(
        self,
        b_roll_text: str,
        duration: float,
        scene_index: int,
        video_id: int | None,
        output_dir: Path,
    ) -> dict:
        """Generate a visual image for one scene clip (VIDP-04, VIDP-05, VIDP-06).

        Selects template type, tries FLUX.1 for ken_burns, falls back to Pillow.
        Does NOT log to visual_log -- that happens once per video in Plan 02's produce().

        Args:
            b_roll_text: B-roll direction text from script line.
            duration: Clip duration in seconds.
            scene_index: Zero-based scene index (used for output filename).
            video_id: DB video ID (passed through, not used here directly).
            output_dir: Directory to write scene PNG files.

        Returns:
            dict with keys: image_path (str), template_type (str), duration (float).
        """
        output_dir = Path(output_dir)

        last_template = self._get_last_template_type(self.channel_id)
        template_type = self._classify_template(b_roll_text, last_template)

        image_path = output_dir / f"scene_{scene_index}.png"

        # Try FLUX.1 only for ken_burns template
        if template_type == "ken_burns":
            flux_result = self._generate_flux_still(
                self._build_flux_prompt(b_roll_text),
                image_path,
            )
            if flux_result is not None:
                return {
                    "image_path": str(image_path),
                    "template_type": template_type,
                    "duration": duration,
                }

        # Pillow fallback for all other templates (and ken_burns when FLUX.1 unavailable)
        self._generate_pillow_fallback(b_roll_text[:60], image_path, template_type)

        return {
            "image_path": str(image_path),
            "template_type": template_type,
            "duration": duration,
        }

    # ------------------------------------------------------------------
    # Main produce() entry point (Plan 02, VIDP-01, VIDP-07, VIDP-08)
    # ------------------------------------------------------------------

    def produce(self, video_id: int) -> dict:
        """Orchestrate full audio-to-video pipeline for a given video_id (VIDP-01, VIDP-07, VIDP-08).

        Reads script JSON, generates TTS audio, Whisper captions, scene visuals,
        assembles them into a 720x1280 MP4 with karaoke captions, SFX intro, and
        CTA outro. Validates output and exports to the renders directory.

        Mock mode: returns fixture data without calling moviepy/kokoro/whisper.

        Args:
            video_id: DB videos.id for the video to produce.

        Returns:
            dict with keys: audio_path, audio_duration, caption_count, video_path,
                           video_duration, template_type, mock.

        Raises:
            FileNotFoundError: If the script JSON file does not exist.
        """
        import json
        import shutil as _shutil
        from collections import Counter

        from ytagent.tools.filesystem import ensure_channel_dirs

        # Step 0: Load script JSON
        row = self.conn.execute(
            "SELECT topic_slug, channel_id FROM videos WHERE id=?", (video_id,)
        ).fetchone()
        if row is None:
            raise ValueError(f"No video found with id={video_id}")
        topic_slug = row["topic_slug"]
        channel_id_from_db = row["channel_id"]

        script_path = Path("data") / channel_id_from_db / "scripts" / f"{topic_slug}.json"
        if not script_path.exists():
            raise FileNotFoundError(f"Script not found: {script_path}")

        with script_path.open() as f:
            script = json.load(f)

        lines = script["lines"]
        cta_text = script.get("cta_text", "Follow for more")

        # Step 1: Mock mode early return
        if self._mock:
            fixture_path = Path(__file__).parent / "fixtures" / "production_fixture.json"
            with fixture_path.open() as f:
                fixture = json.load(f)

            # Resolve template placeholders
            fixture["audio_path"] = fixture["audio_path"].format(
                channel_id=channel_id_from_db, topic_slug=topic_slug
            )
            fixture["video_path"] = fixture["video_path"].format(
                channel_id=channel_id_from_db, topic_slug=topic_slug
            )

            dirs = ensure_channel_dirs(channel_id_from_db)
            audio_dest = dirs["audio"] / f"{topic_slug}_narration.wav"
            fixture_wav = Path(__file__).parent / "fixtures" / "production_audio.wav"
            _shutil.copy2(str(fixture_wav), str(audio_dest))

            logger.info(f"[production] Mock mode: returning fixture for {topic_slug}")
            return fixture

        # Step 2: Generate audio (AUDO-01, AUDO-03)
        narration_text = " ".join(line["narration"] for line in lines)
        dirs = ensure_channel_dirs(channel_id_from_db)
        audio_path = dirs["audio"] / f"{topic_slug}_narration.wav"
        audio_info = self.generate_audio(narration_text, audio_path)

        # Step 3: Generate captions (AUDO-02)
        word_timings = self.generate_captions(audio_path)

        # Step 4: Generate scene visuals (VIDG-02/04, VIDP-04, VIDP-05)
        scene_dir = dirs["renders"] / f"{topic_slug}_scenes"
        scene_dir.mkdir(parents=True, exist_ok=True)
        scene_duration = audio_info["duration"] / len(lines)

        wan2gp_client = self._detect_wan2gp(scene_dir)
        scene_visuals = []
        try:
            for i, line in enumerate(lines):
                if wan2gp_client is not None:
                    clip_path = scene_dir / f"scene_{i}.mp4"
                    try:
                        wan2gp_client.generate_clip(
                            prompt=self._build_wan2gp_prompt(line["b_roll"]),
                            output_path=clip_path,
                        )
                        scene_visuals.append({
                            "video_path": str(clip_path),
                            "template_type": "ai_video",
                            "duration": self.config.wan2gp.video_length / 24.0,
                        })
                    except Exception as e:
                        logger.warning(
                            f"[production] wan2gp clip {i} failed: {e} "
                            f"-- falling back to Pillow for this clip"
                        )
                        sv = self.make_scene_visual(
                            line["b_roll"], scene_duration, i, video_id, scene_dir,
                        )
                        scene_visuals.append(sv)
                else:
                    sv = self.make_scene_visual(
                        line["b_roll"], scene_duration, i, video_id, scene_dir,
                    )
                    scene_visuals.append(sv)
        finally:
            # SC4: always release VRAM, even on exception
            if wan2gp_client is not None:
                wan2gp_client.close()

        # Step 5: Assemble video (VIDP-01)
        from moviepy import CompositeVideoClip, concatenate_videoclips

        scene_clips = [self._make_scene_moviepy_clip(sv) for sv in scene_visuals]
        video_base = concatenate_videoclips(scene_clips, method="compose")

        # Step 6: Add audio (D-12)
        mixed_audio = self._mix_audio(audio_path, Path(self.config.production.sfx_path))
        video_with_audio = video_base.with_audio(mixed_audio)

        # Step 7: Add captions (VIDP-02)
        caption_clips = self._make_caption_clips(word_timings)

        # Step 8: Add CTA overlay (VIDP-03, D-14)
        cta_clip = self._make_cta_overlay(cta_text, audio_info["duration"])

        # Step 9: Composite final video (VIDG-05: 720x1280 LTX-2 native portrait)
        final = CompositeVideoClip(
            [video_with_audio] + caption_clips + [cta_clip],
            size=(720, 1280),
        )

        # Step 10: Export (VIDP-08)
        output_path = dirs["renders"] / f"{topic_slug}.mp4"
        final.write_videofile(
            str(output_path),
            fps=30,
            codec="libx264",
            audio_codec="aac",
            preset="ultrafast",
            logger=None,
        )
        final.close()

        # Step 11: Validate output (VIDP-07)
        assert output_path.stat().st_size > 100_000, (
            f"Output video too small: {output_path.stat().st_size} bytes"
        )

        import json as json_mod
        import subprocess

        probe = subprocess.run(
            [
                "ffprobe",
                "-v", "quiet",
                "-print_format", "json",
                "-show_streams",
                "-show_format",
                str(output_path),
            ],
            capture_output=True,
            text=True,
            check=True,
        )
        data = json_mod.loads(probe.stdout)
        duration = float(data["format"]["duration"])
        # The hard cap is the Shorts limit (60s + 5s tolerance). The lower
        # bound used to be a flat 40s, but that assumes the script always
        # generates ~9 lines; shorter scripts (4-7 lines) produce 20-35s
        # videos that are still valid Shorts. Floor the minimum on the
        # actual sum of scene durations so MoviePy truncation still trips
        # the assertion.
        expected_total_s = sum(sv["duration"] for sv in scene_visuals)
        min_duration_s = min(40.0, expected_total_s * 0.90)
        assert min_duration_s <= duration <= 65.0, (
            f"Video duration {duration:.1f}s outside "
            f"{min_duration_s:.1f}-65s range (expected ~{expected_total_s:.1f}s "
            f"from {len(scene_visuals)} scenes)"
        )
        has_audio = any(s["codec_type"] == "audio" for s in data.get("streams", []))
        assert has_audio, "No audio track in output video"

        # VIDG-05: resolution must be 720x1280
        video_streams = [s for s in data.get("streams", []) if s["codec_type"] == "video"]
        assert video_streams, "No video stream in output"
        w, h = video_streams[0]["width"], video_streams[0]["height"]
        assert (w, h) == (720, 1280), f"Video resolution {w}x{h} != 720x1280"

        # Step 12: Log template type (VIDP-06)
        template_counts = Counter(sv["template_type"] for sv in scene_visuals)
        dominant_template = template_counts.most_common(1)[0][0]
        self._log_template_type(video_id, dominant_template)

        # Step 13: Cleanup scene images
        _shutil.rmtree(str(scene_dir), ignore_errors=True)

        # Step 14: Return metadata
        logger.info(f"[production] Video produced: {output_path} ({duration:.1f}s)")
        return {
            "audio_path": str(audio_path),
            "audio_duration": audio_info["duration"],
            "caption_count": len(word_timings),
            "video_path": str(output_path),
            "video_duration": duration,
            "template_type": dominant_template,
            "mock": False,
        }

    # ------------------------------------------------------------------
    # Video assembly helpers (Plan 02, VIDP-01, VIDP-02, VIDP-03)
    # ------------------------------------------------------------------

    def _make_caption_clips(self, word_timings: list[dict]) -> list:
        """Create karaoke-style TextClip objects for each word (VIDP-02, D-04, D-05, D-07).

        Args:
            word_timings: List of {"word": str, "start": float, "end": float} dicts.

        Returns:
            List of moviepy TextClip objects, each set to start and duration.
        """
        from moviepy import TextClip

        # Use a fixed-height box so every word has the same bounding box.
        # This prevents vertical jitter from variable character heights.
        caption_h = int(self.config.production.caption_font_size * 1.8)
        caption_y = int(1280 * self.config.production.caption_y_position)

        clips = []
        for w in word_timings:
            duration = max(w["end"] - w["start"], 0.05)
            clip = (
                TextClip(
                    text=w["word"],
                    font=self.config.production.caption_font,
                    font_size=self.config.production.caption_font_size,
                    color="white",
                    stroke_color="black",
                    stroke_width=3,
                    size=(720, caption_h),
                    method="caption",
                )
                .with_duration(duration)
                .with_start(w["start"])
                .with_position(("center", caption_y))
            )
            clips.append(clip)
        return clips

    def _make_scene_moviepy_clip(self, scene_visual_dict: dict):
        """Convert a scene_visual dict to a MoviePy clip (VIDG-02, VIDG-03, VIDP-04).

        Two input shapes:
        - ``{"video_path": <mp4>, ...}``  -> ``VideoFileClip`` (wan2gp output)
        - ``{"image_path": <png>, ...}``  -> ``ImageClip`` (Pillow fallback),
          resized to 720x1280.

        Args:
            scene_visual_dict: dict with either ``video_path`` or ``image_path`` plus
                ``template_type`` (str) and ``duration`` (float).

        Returns:
            A moviepy ``VideoFileClip`` or ``ImageClip`` (with optional zoom transform).
        """
        import numpy as np
        from moviepy import ImageClip, VideoFileClip
        from PIL import Image

        duration = scene_visual_dict["duration"]
        template_type = scene_visual_dict["template_type"]

        # wan2gp path (VIDG-02): MP4 clip already rendered at target resolution
        if "video_path" in scene_visual_dict:
            return VideoFileClip(scene_visual_dict["video_path"])

        # Pillow fallback path (VIDG-04): ImageClip resized to 720x1280
        image_path = scene_visual_dict["image_path"]
        img = Image.open(image_path).convert("RGB")
        if img.size != (720, 1280):
            img = img.resize((720, 1280), Image.LANCZOS)
        np_array = np.array(img)

        clip = ImageClip(np_array).with_duration(duration)

        if template_type == "ken_burns":
            def zoom_fn(get_frame, t):
                frame = get_frame(t)
                scale = 1.0 + 0.15 * (t / duration)
                h, w = frame.shape[:2]
                new_w = int(w * scale)
                new_h = int(h * scale)
                pil_frame = Image.fromarray(frame)
                resized = pil_frame.resize((new_w, new_h), Image.LANCZOS)
                left = (new_w - w) // 2
                top = (new_h - h) // 2
                cropped = resized.crop((left, top, left + w, top + h))
                return np.array(cropped)

            clip = clip.transform(zoom_fn, apply_to="mask")

        return clip

    def _mix_audio(self, narration_path, sfx_path):
        """Mix narration WAV with brand SFX at video start (D-12, VIDP-03).

        SFX is capped at 0.5 seconds and overlaid on the narration start.
        The total duration is always narration.duration.

        Args:
            narration_path: Path to the narration WAV file.
            sfx_path: Path to the intro SFX WAV file.

        Returns:
            CompositeAudioClip or AudioFileClip.
        """
        from moviepy import AudioFileClip, CompositeAudioClip

        narration = AudioFileClip(str(narration_path))
        sfx_path = Path(sfx_path)

        if sfx_path.exists() and sfx_path.stat().st_size > 0:
            sfx = AudioFileClip(str(sfx_path)).with_duration(0.5)
            return CompositeAudioClip([sfx, narration])

        return narration

    def _make_cta_overlay(self, cta_text: str | None, video_duration: float):
        """Create a CTA text overlay for the final 3 seconds of the video (D-14, VIDP-03).

        Args:
            cta_text: Call-to-action text. Defaults to "Follow for more" if empty/None.
            video_duration: Total video duration in seconds.

        Returns:
            A moviepy TextClip positioned at the video end.
        """
        from moviepy import TextClip

        if not cta_text:
            cta_text = "Follow for more"

        clip = (
            TextClip(
                text=cta_text,
                font=self.config.production.caption_font,
                font_size=56,
                color="white",
                stroke_color="black",
                stroke_width=2,
                method="label",
            )
            .with_position(("center", 0.45), relative=True)
            .with_start(video_duration - 3.0)
            .with_duration(3.0)
        )
        return clip

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _load_font(self, size: int):
        """Load the configured caption font, falling back to default if not found."""
        from PIL import ImageFont
        try:
            return ImageFont.truetype(self.config.production.caption_font, size)
        except (IOError, OSError):
            return ImageFont.load_default()

    def _draw_centered_text(self, draw, text: str, font, W: int, H: int, fill=(255, 255, 255)):
        """Draw text centered horizontally at 65% down the frame."""
        y_pos = int(H * self.config.production.caption_y_position)
        draw.text((W // 2, y_pos), text, font=font, fill=fill, anchor="mm")
