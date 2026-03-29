"""SeoThumbnailAgent: generates SEO metadata and thumbnail for a YouTube Short.

Uses Claude tool_use to produce two title variants, description, 15 tags, 3 hashtags,
and a thumbnail prompt in one API call. Generates a 1280x720 thumbnail via FLUX.1-schnell
(HuggingFace free API) with Pillow fallback for $0 dev mode.
"""

import json
import sqlite3
import time
from pathlib import Path

from loguru import logger

from ytagent.agents.base import BaseAgent, RETRYABLE, BACKOFF
from ytagent.config.models import AppConfig
from ytagent.db.helpers import get_rating_averages, get_rejection_feedback
from ytagent.db.state_machine import PipelineState, advance_state


# ---------------------------------------------------------------------------
# Module-level tool definition (exported for testing)
# ---------------------------------------------------------------------------

SEO_THUMBNAIL_TOOL: dict = {
    "name": "generate_seo_metadata",
    "description": (
        "Generate SEO metadata and a thumbnail image prompt for a YouTube Short documentary. "
        "Return two stylistically different title variants, a keyword-optimized description, "
        "15 tags (mix of broad niche and specific topic), 3 hashtags (must include #Shorts), "
        "a cinematic thumbnail image prompt, and bold thumbnail text (3-5 words)."
    ),
    "input_schema": {
        "type": "object",
        "required": [
            "title_a",
            "title_b",
            "description",
            "tags",
            "hashtags",
            "thumbnail_prompt",
            "thumbnail_text",
        ],
        "properties": {
            "title_a": {
                "type": "string",
                "description": (
                    "Provocative curiosity-gap title variant. Must be <=70 characters. "
                    "Create FOMO or shock — e.g. 'The $50B Lie Nobody Talks About'."
                ),
            },
            "title_b": {
                "type": "string",
                "description": (
                    "Informational intrigue title variant. Must be <=70 characters. "
                    "Factual but compelling — e.g. 'How One Decision Bankrupted a $50B Company'."
                ),
            },
            "description": {
                "type": "string",
                "description": (
                    "YouTube video description. First 150 characters must be search-optimized "
                    "(include topic keyword). Include a call-to-action and relevant hashtags."
                ),
            },
            "tags": {
                "type": "array",
                "description": (
                    "Exactly 15 YouTube tags. Mix broad niche tags (e.g. 'artificial intelligence', "
                    "'tech news') with specific topic tags (e.g. 'OpenAI water usage'). "
                    "Each tag is a short string."
                ),
                "items": {"type": "string"},
                "minItems": 15,
                "maxItems": 15,
            },
            "hashtags": {
                "type": "array",
                "description": (
                    "Exactly 3 hashtags to include at the end of the description. "
                    "Must include #Shorts. Each starts with #."
                ),
                "items": {"type": "string"},
                "minItems": 3,
                "maxItems": 3,
            },
            "thumbnail_prompt": {
                "type": "string",
                "description": (
                    "Cinematic image generation prompt for FLUX.1. Describe a dramatic, "
                    "high-contrast scene that captures the video's core tension. "
                    "Style: photorealistic, dark atmosphere, cinematic lighting."
                ),
            },
            "thumbnail_text": {
                "type": "string",
                "description": (
                    "Bold overlay text for the thumbnail. 3-5 words maximum. "
                    "All caps. Distills the hook into a punchy phrase — e.g. 'THE $50B LIE'."
                ),
            },
        },
    },
}

# ---------------------------------------------------------------------------
# Accent color mapping (per D-11: topic-keyword to color)
# ---------------------------------------------------------------------------

ACCENT_COLORS = {
    "crime": (220, 38, 38),       # red
    "scandal": (220, 38, 38),
    "corruption": (220, 38, 38),
    "murder": (220, 38, 38),
    "tech": (59, 130, 246),       # blue
    "ai": (59, 130, 246),
    "robot": (59, 130, 246),
    "cyber": (59, 130, 246),
    "money": (34, 197, 94),       # green
    "finance": (34, 197, 94),
    "billion": (234, 179, 8),     # gold
    "economy": (34, 197, 94),
    "default": (147, 51, 234),    # purple
}


def _get_accent_color(topic_keyword: str) -> tuple:
    """Return an accent color tuple based on keywords in the topic title."""
    topic_lower = topic_keyword.lower()
    for key in ACCENT_COLORS:
        if key == "default":
            continue
        if key in topic_lower:
            return ACCENT_COLORS[key]
    return ACCENT_COLORS["default"]


# ---------------------------------------------------------------------------
# SeoThumbnailAgent class
# ---------------------------------------------------------------------------


class SeoThumbnailAgent(BaseAgent):
    """Generates SEO metadata + thumbnail for a produced video.

    Mock mode: loads fixture from seo_thumbnail_fixture.json, saves to disk,
    advances state to SEO_DONE.

    Live mode: calls yt-dlp for competitor context, calls Claude tool_use for
    metadata, generates 1280x720 thumbnail via FLUX.1-schnell or Pillow fallback.
    """

    name = "seo_thumbnail"
    fixture_file = "seo_thumbnail_fixture.json"

    def __init__(
        self,
        conn: sqlite3.Connection,
        config: AppConfig,
        channel_id: str = "default",
    ):
        super().__init__(channel_id=channel_id)
        self.conn = conn
        self.config = config
        # Reuse script model for SEO generation (per plan spec)
        self.model = config.agents.script_model

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def generate_metadata(self, video_id: int) -> dict:
        """Generate SEO metadata and thumbnail for the given video.

        Reads script JSON from disk, generates metadata via Claude (or fixture
        in mock mode), saves metadata JSON and thumbnail PNG, advances to SEO_DONE.

        Returns the metadata dict.
        Raises on failure after advancing to FAILED_SEO.
        """
        try:
            # Look up video record
            row = self.conn.execute(
                "SELECT topic_slug, channel_id FROM videos WHERE id=?", (video_id,)
            ).fetchone()
            if row is None:
                raise ValueError(f"Video {video_id} not found")

            topic_slug = row["topic_slug"]
            channel_id = row["channel_id"]

            # Load script JSON
            script_path = Path(f"data/{channel_id}/scripts/{topic_slug}.json")
            script = json.loads(script_path.read_text())

            # Build context from historical ratings (D-10) and rejection feedback (D-07)
            rating_context = ""
            avgs = get_rating_averages(self.conn, channel_id)
            if avgs:
                lowest_dim = min(
                    [("hook strength", avgs["avg_hook"]),
                     ("retention potential", avgs["avg_retention"]),
                     ("uniqueness", avgs["avg_uniqueness"])],
                    key=lambda x: x[1],
                )
                rating_context = (
                    f"\n\n## Historical Quality Ratings (last {avgs['sample_size']} videos)\n"
                    f"- Hook Strength avg: {avgs['avg_hook']:.1f}/10\n"
                    f"- Retention Potential avg: {avgs['avg_retention']:.1f}/10\n"
                    f"- Uniqueness avg: {avgs['avg_uniqueness']:.1f}/10\n"
                    f"Focus on improving {lowest_dim[0]} (currently lowest at {lowest_dim[1]:.1f}).\n"
                )

            rejection_context = ""
            feedback = get_rejection_feedback(self.conn, video_id)
            if feedback:
                issues_str = ", ".join(feedback["issues"]) if feedback.get("issues") else "none specified"
                freetext_str = feedback.get("freetext") or "none"
                rejection_context = (
                    f"\n\n## Previous Attempt Feedback\n"
                    f"This video was previously rejected.\n"
                    f"Issues flagged: {issues_str}\n"
                    f"Reviewer notes: {freetext_str}\n"
                    f"Address these concerns in this new attempt.\n"
                )

            if self._mock:
                logger.info(
                    "[seo_thumbnail] Mock mode -- returning fixture metadata (no API key)"
                )
                fixture = self._load_fixture()
                metadata = fixture["tool_input"]
            else:
                competitor_data = self._fetch_competitor_data(
                    script.get("topic_title", topic_slug)
                )
                metadata = self._call_claude(script, competitor_data, rating_context, rejection_context)

            # Validate field constraints (log warnings, don't fail)
            if len(metadata.get("title_a", "")) > 70:
                logger.warning(
                    f"[seo_thumbnail] title_a exceeds 70 chars: {len(metadata['title_a'])}"
                )
            if len(metadata.get("title_b", "")) > 70:
                logger.warning(
                    f"[seo_thumbnail] title_b exceeds 70 chars: {len(metadata['title_b'])}"
                )
            if len(metadata.get("tags", [])) != 15:
                logger.warning(
                    f"[seo_thumbnail] tags count: {len(metadata.get('tags', []))} (expected 15)"
                )
            if len(metadata.get("hashtags", [])) != 3:
                logger.warning(
                    f"[seo_thumbnail] hashtags count: {len(metadata.get('hashtags', []))} (expected 3)"
                )

            # Generate thumbnail
            self._generate_thumbnail(
                flux_prompt=metadata.get("thumbnail_prompt", ""),
                text=metadata.get("thumbnail_text", topic_slug.upper()),
                topic_slug=topic_slug,
                channel_id=channel_id,
                topic_title=script.get("topic_title", ""),
            )

            # Save metadata JSON
            metadata_dir = Path(f"data/{channel_id}/metadata")
            metadata_dir.mkdir(parents=True, exist_ok=True)
            metadata_path = metadata_dir / f"{topic_slug}.json"
            with open(metadata_path, "w") as f:
                json.dump(metadata, f, indent=2)
            logger.info(
                f"[seo_thumbnail] Saved metadata to {metadata_path}"
            )

            # Advance state
            advance_state(self.conn, video_id, PipelineState.SEO_DONE)
            logger.info(
                f"[seo_thumbnail] Video {video_id} advanced to SEO_DONE"
            )

            return metadata

        except Exception as e:
            logger.error(f"[seo_thumbnail] Video {video_id} failed: {e}")
            advance_state(
                self.conn, video_id, PipelineState.FAILED_SEO, error=str(e)
            )
            raise

    # ------------------------------------------------------------------
    # Private helpers
    # ------------------------------------------------------------------

    def _fetch_competitor_data(self, topic_keyword: str) -> list[dict]:
        """Fetch top 10 competitor video titles/descriptions via yt-dlp.

        Returns a list of dicts with 'title' and 'description' keys.
        Returns empty list on any error (graceful degradation).
        """
        try:
            import yt_dlp  # lazy import — only in live mode

            ydl_opts = {
                "quiet": True,
                "extract_flat": True,
                "skip_download": True,
                "playlistend": 10,
            }
            query = f"ytsearch10:{topic_keyword}"
            with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                info = ydl.extract_info(query, download=False)
                entries = info.get("entries", []) if info else []
                return [
                    {
                        "title": e.get("title", ""),
                        "description": (e.get("description") or "")[:500],
                    }
                    for e in entries
                ]
        except Exception as e:
            logger.warning(
                f"[seo_thumbnail] Competitor fetch failed (non-fatal): {e}"
            )
            return []

    def _call_claude(
        self,
        script: dict,
        competitor_data: list[dict],
        rating_context: str = "",
        rejection_context: str = "",
    ) -> dict:
        """Call Claude tool_use to generate SEO metadata.

        Per D-07/D-08: two title variants (curiosity-gap + informational).
        Uses BACKOFF/RETRYABLE from base.py, same as ScriptAgent pattern.
        """
        system_prompt = (
            "You are an expert YouTube SEO strategist for a documentary channel covering "
            "money psychology, AI disruption, controversial business histories, and financial crime. "
            "Think Coffeezilla meets Cold Fusion.\n\n"
            "## Title Strategy\n"
            "Generate two stylistically different title variants:\n"
            "- title_a: Provocative curiosity-gap style. Creates FOMO or shock. <=70 characters.\n"
            "- title_b: Informational intrigue style. Factual but compelling. <=70 characters.\n\n"
            "## Description Strategy\n"
            "- First 150 characters must be search-optimized (include the main topic keyword)\n"
            "- Include a call-to-action (e.g. 'Follow for more...')\n"
            "- End with the 3 hashtags\n\n"
            "## Tag Strategy\n"
            "- Generate exactly 15 tags\n"
            "- Mix broad niche tags (e.g. 'AI news', 'tech documentary') with specific topic tags\n"
            "- Include long-tail keywords that match how people search\n\n"
            "## Thumbnail Strategy\n"
            "- thumbnail_prompt: Dramatic, high-contrast cinematic scene. "
            "Dark atmosphere, intense lighting, photorealistic. Capture the video's core tension.\n"
            "- thumbnail_text: 3-5 bold all-caps words that distill the hook.\n"
        ) + rating_context + rejection_context

        # Build user message with script content and competitor context
        narration_text = " ".join(
            line.get("narration", "") for line in script.get("lines", [])
        )
        competitor_titles = "\n".join(
            f"- {c['title']}" for c in competitor_data[:10] if c.get("title")
        )
        competitor_section = (
            f"\n\nTop competing videos on this topic:\n{competitor_titles}"
            if competitor_titles
            else ""
        )

        user_msg = (
            f"Generate SEO metadata for this YouTube Short:\n\n"
            f"Topic Title: {script.get('topic_title', '')}\n"
            f"Script Narration: {narration_text}\n"
            f"Hook Style: {script.get('hook_style', '')}\n"
            f"Narrative Arc: {script.get('narrative_arc', '')}"
            f"{competitor_section}"
        )

        result = None
        for attempt, delay in enumerate(BACKOFF):
            try:
                response = self._client.messages.create(
                    model=self.model,
                    max_tokens=2000,
                    system=system_prompt,
                    messages=[{"role": "user", "content": user_msg}],
                    tools=[SEO_THUMBNAIL_TOOL],
                    tool_choice={"type": "tool", "name": "generate_seo_metadata"},
                )
                self._log_call(response)

                # Extract tool_use block from response
                tool_use_block = None
                for block in response.content:
                    if block.type == "tool_use":
                        tool_use_block = block
                        break

                if tool_use_block is None:
                    raise ValueError("No tool_use block in response")

                # block.input is already a dict — do NOT json.loads it
                result = tool_use_block.input
                break

            except RETRYABLE as e:
                if attempt == len(BACKOFF) - 1:
                    raise
                logger.warning(
                    f"[seo_thumbnail] Retry {attempt + 1} after {delay}s: {e}"
                )
                time.sleep(delay)

        return result

    def _generate_thumbnail(
        self,
        flux_prompt: str,
        text: str,
        topic_slug: str,
        channel_id: str,
        topic_title: str,
    ) -> Path:
        """Generate the thumbnail PNG. Try FLUX.1 first, fall back to Pillow.

        Returns the output path.
        """
        output_path = Path(f"data/{channel_id}/thumbnails/{topic_slug}.png")
        output_path.parent.mkdir(parents=True, exist_ok=True)

        # Try FLUX.1 (live mode, HF token required)
        flux_result = self._generate_flux_thumbnail(flux_prompt, output_path)
        if flux_result is not None:
            return flux_result

        # Pillow fallback ($0 dev mode)
        accent = _get_accent_color(topic_title)
        return self._generate_pillow_thumbnail(text, output_path, accent)

    def _generate_flux_thumbnail(self, prompt: str, output_path: Path) -> "Path | None":
        """Generate thumbnail via FLUX.1-schnell on HuggingFace Inference API.

        Returns output_path on success, None if no token or on any failure.
        """
        import os
        token = os.getenv(self.config.production.hf_token_env)
        if not token:
            logger.info(
                "[seo_thumbnail] No HF_TOKEN set — skipping FLUX.1, using Pillow fallback"
            )
            return None

        try:
            from huggingface_hub import InferenceClient  # lazy import
            from PIL import Image  # lazy import

            client = InferenceClient(api_key=token)
            image = client.text_to_image(
                prompt=prompt,
                model="black-forest-labs/FLUX.1-schnell",
                width=1280,
                height=720,
            )

            # Ensure exact 1280x720 size (API may return different dimensions)
            if image.size != (1280, 720):
                image = image.resize((1280, 720), Image.LANCZOS)

            image.save(str(output_path))
            logger.info(
                f"[seo_thumbnail] FLUX.1 thumbnail saved to {output_path}"
            )
            return output_path

        except Exception as e:
            logger.warning(
                f"[seo_thumbnail] FLUX.1 generation failed (non-fatal): {e}"
            )
            return None

    def _generate_pillow_thumbnail(
        self, text: str, output_path: Path, accent_color: tuple
    ) -> Path:
        """Generate a dark gradient thumbnail with centered text overlay via Pillow.

        Canvas: 1280x720, dark gradient background, accent bar at bottom 8%.
        Text: centered, white with black stroke, uppercase.
        """
        from PIL import Image, ImageDraw, ImageFont  # lazy import

        # Dark gradient background
        img = Image.new("RGB", (1280, 720), (10, 10, 20))
        draw = ImageDraw.Draw(img)

        # Draw gradient: subtle lightening from top to bottom
        for y in range(720):
            lum = int(10 + (y / 720) * 20)
            draw.line([(0, y), (1280, y)], fill=(lum, lum, lum + 10))

        # Accent bar at bottom 8%
        bar_h = int(720 * 0.08)
        draw.rectangle([(0, 720 - bar_h), (1280, 720)], fill=accent_color)

        # Load font with fallback
        try:
            font = ImageFont.truetype("arial.ttf", 90)
        except (OSError, IOError):
            font = ImageFont.load_default(size=90)

        # Draw centered text with stroke
        draw.text(
            (640, 360),
            text.upper(),
            font=font,
            fill=(255, 255, 255),
            anchor="mm",
            stroke_width=4,
            stroke_fill=(0, 0, 0),
        )

        img.save(str(output_path), "PNG")
        logger.info(
            f"[seo_thumbnail] Pillow thumbnail saved to {output_path}"
        )
        return output_path
