"""Pydantic schemas for stage outputs and research data records.

These are the structural contract between stages. A stage's output must
validate against its schema before the stage is marked verified_at; an
external data record must validate before it enters the candidate pool.
Content-quality rules (tension words, definition hooks) stay in the stage —
these schemas only enforce shape, types, and hard numeric bounds.
"""

from typing import Literal

from pydantic import BaseModel, Field, field_validator

HOOK_STYLES = ("shocking_stat", "question", "bold_claim", "mini_story", "controversy")
NARRATIVE_ARCS = ("mystery_reveal", "underdog_rise", "downfall", "cause_and_effect")
SECTIONS = ("hook", "setup", "conflict", "resolution", "cta")


class ScriptLine(BaseModel):
    model_config = {"extra": "ignore"}
    narration: str = Field(min_length=1)
    b_roll: str
    section: Literal[SECTIONS]  # type: ignore[valid-type]


class ScriptModel(BaseModel):
    """Structural contract for ScriptAgent output. The numeric word-count bound
    is a soft ceiling here — the stage's own _validate enforces the tighter
    config.video.max_narration_words rule on recomputed counts."""

    model_config = {"extra": "ignore"}
    topic_slug: str = Field(min_length=1)
    topic_title: str = Field(min_length=1)
    trend_score: float
    source: str
    hook_style: Literal[HOOK_STYLES]  # type: ignore[valid-type]
    narrative_arc: Literal[NARRATIVE_ARCS]  # type: ignore[valid-type]
    word_count: int = Field(ge=0)
    cta_text: str
    lines: list[ScriptLine] = Field(min_length=1)


class SeoMetadata(BaseModel):
    """Structural contract for SeoThumbnailAgent output."""

    model_config = {"extra": "ignore"}
    title_a: str = Field(min_length=1, max_length=100)
    title_b: str = Field(min_length=1, max_length=100)
    description: str = Field(min_length=1)
    tags: list[str] = Field(min_length=10, max_length=20)
    hashtags: list[str] = Field(min_length=3, max_length=3)
    thumbnail_prompt: str = Field(min_length=1)
    thumbnail_text: str = Field(min_length=1)

    @field_validator("hashtags")
    @classmethod
    def must_include_shorts(cls, v: list[str]) -> list[str]:
        if not any(h.lower() == "#shorts" for h in v):
            raise ValueError("hashtags must include #Shorts")
        return v


class Topic(BaseModel):
    model_config = {"extra": "ignore"}
    rank: int = Field(ge=1)
    title: str = Field(min_length=1)
    score: float = Field(ge=0.0)
    keywords: list[str]
    source: str


class TopicQueue(BaseModel):
    model_config = {"extra": "ignore"}
    channel_id: str
    generated_at: str
    topics: list[Topic]
    partial: bool = False


class ScrapedVideo(BaseModel):
    """A single record returned by a research data source (yt-dlp / API).
    Invalid records are dropped, not fatal — research degrades gracefully."""

    model_config = {"extra": "ignore"}
    title: str = Field(min_length=1)
    view_count: int = Field(ge=0)
    upload_date: str = ""
    video_id: str = ""
    channel: str = ""
