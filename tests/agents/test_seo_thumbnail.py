"""Tests for SeoThumbnailAgent — covers all SEO-* and THMB-* requirements.

Uses mock mode (no API key) throughout — fixture provides correct structured output.
"""
import json
import os
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from ytagent.stages.seo_thumbnail import (
    ACCENT_COLORS,
    SEO_THUMBNAIL_TOOL,
    SeoThumbnailAgent,
    _get_accent_color,
)
from ytagent.config.models import AppConfig
from ytagent.db.state_machine import PipelineState, advance_state, create_video


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

_SCRIPT_FIXTURE_PATH = (
    Path(__file__).parent.parent.parent
    / "ytagent"
    / "stages"
    / "fixtures"
    / "script_fixture.json"
)


@pytest.fixture
def seo_agent_with_video(conn, tmp_path, monkeypatch):
    """Create a video at PRODUCED state + wired SeoThumbnailAgent."""
    channel_id = "test-channel"
    topic_slug = "hidden-cost-of-ai-training"

    # Create video and advance to SCRIPTED (SeoThumbnailAgent runs from SCRIPTED)
    vid = create_video(conn, channel_id, topic_slug)
    advance_state(conn, vid, PipelineState.SCRIPTED)

    # Write script fixture to tmp_path
    script_dir = tmp_path / channel_id / "scripts"
    script_dir.mkdir(parents=True)
    script_content = json.loads(_SCRIPT_FIXTURE_PATH.read_text())
    (script_dir / f"{topic_slug}.json").write_text(json.dumps(script_content))

    # Monkeypatch Path in seo_thumbnail so data/ resolves to tmp_path/
    original_path = Path

    def patched_path(*args, **kwargs):
        path_str = str(args[0]) if args else ""
        if path_str.startswith("data/"):
            return tmp_path / path_str[len("data/"):]
        return original_path(*args, **kwargs)

    # Carry over class methods we depend on by delegating all attribute access
    patched_path.cwd = original_path.cwd
    monkeypatch.setattr("ytagent.stages.seo_thumbnail.Path", patched_path)

    agent = SeoThumbnailAgent(conn=conn, config=AppConfig(), channel_id=channel_id)
    return agent, vid, tmp_path


# ---------------------------------------------------------------------------
# SEO-01: Competitor data fetch
# ---------------------------------------------------------------------------

def test_fetch_competitor_titles_mock(conn, monkeypatch):
    """SEO-01: _fetch_competitor_data returns list of dicts with title/description."""
    mock_entries = [
        {"title": f"Title {i}", "description": f"Desc {i}"}
        for i in range(10)
    ]
    mock_info = {"entries": mock_entries}

    mock_ydl_instance = MagicMock()
    mock_ydl_instance.__enter__ = MagicMock(return_value=mock_ydl_instance)
    mock_ydl_instance.__exit__ = MagicMock(return_value=False)
    mock_ydl_instance.extract_info = MagicMock(return_value=mock_info)

    mock_ydl_class = MagicMock(return_value=mock_ydl_instance)
    monkeypatch.setitem(__import__("sys").modules, "yt_dlp", MagicMock(YoutubeDL=mock_ydl_class))

    agent = SeoThumbnailAgent(conn=conn, config=AppConfig(), channel_id="test-channel")
    result = agent._fetch_competitor_data("ai technology")

    assert isinstance(result, list)
    assert len(result) == 10
    for item in result:
        assert "title" in item
        assert "description" in item


# ---------------------------------------------------------------------------
# SEO-02: Title length and variants
# ---------------------------------------------------------------------------

def test_title_length_validation(seo_agent_with_video):
    """SEO-02: Both title variants are <=70 characters."""
    agent, vid, tmp_path = seo_agent_with_video
    result = agent.generate_metadata(vid)

    assert "title_a" in result
    assert "title_b" in result
    assert isinstance(result["title_a"], str)
    assert isinstance(result["title_b"], str)
    assert len(result["title_a"]) <= 70, f"title_a too long: {len(result['title_a'])} chars"
    assert len(result["title_b"]) <= 70, f"title_b too long: {len(result['title_b'])} chars"


def test_title_variants_different(seo_agent_with_video):
    """SEO-02 D-07/D-08: title_a and title_b must be distinct strings."""
    agent, vid, tmp_path = seo_agent_with_video
    result = agent.generate_metadata(vid)

    assert result["title_a"] != result["title_b"], (
        "title_a and title_b should be distinct variants"
    )


# ---------------------------------------------------------------------------
# SEO-03: Description format
# ---------------------------------------------------------------------------

def test_description_format(seo_agent_with_video):
    """SEO-03: Description is non-empty and first 150 chars contain topic keyword."""
    agent, vid, tmp_path = seo_agent_with_video
    result = agent.generate_metadata(vid)

    desc = result.get("description", "")
    assert isinstance(desc, str)
    assert len(desc) > 0

    # First 150 chars should contain at least one relevant keyword
    first_150 = desc[:150].lower()
    assert any(
        kw in first_150
        for kw in ["ai", "training", "cost", "hidden", "data", "water", "intelligence"]
    ), f"Description first 150 chars lacks topic keyword: {first_150!r}"


# ---------------------------------------------------------------------------
# SEO-04: Tag and hashtag counts
# ---------------------------------------------------------------------------

def test_tag_and_hashtag_counts(seo_agent_with_video):
    """SEO-04: Exactly 15 tags (non-empty strings) and 3 hashtags starting with #."""
    agent, vid, tmp_path = seo_agent_with_video
    result = agent.generate_metadata(vid)

    tags = result.get("tags", [])
    assert len(tags) == 15, f"Expected 15 tags, got {len(tags)}"
    for tag in tags:
        assert isinstance(tag, str) and len(tag) > 0

    hashtags = result.get("hashtags", [])
    assert len(hashtags) == 3, f"Expected 3 hashtags, got {len(hashtags)}"
    for ht in hashtags:
        assert ht.startswith("#"), f"Hashtag missing # prefix: {ht!r}"
    assert "#Shorts" in hashtags, f"#Shorts missing from hashtags: {hashtags}"


# ---------------------------------------------------------------------------
# SEO-05: Metadata output path
# ---------------------------------------------------------------------------

def test_metadata_output_path(seo_agent_with_video):
    """SEO-05: Metadata JSON written to correct path with required keys."""
    agent, vid, tmp_path = seo_agent_with_video
    agent.generate_metadata(vid)

    metadata_path = tmp_path / "test-channel" / "metadata" / "hidden-cost-of-ai-training.json"
    assert metadata_path.exists(), f"Metadata file not found at {metadata_path}"

    data = json.loads(metadata_path.read_text())
    for key in ("title_a", "title_b", "description", "tags", "hashtags"):
        assert key in data, f"Missing key {key!r} in saved metadata"


# ---------------------------------------------------------------------------
# THMB-01: Thumbnail prompt present
# ---------------------------------------------------------------------------

def test_thumbnail_prompt_present(seo_agent_with_video):
    """THMB-01: thumbnail_prompt is a non-empty string with length > 20."""
    agent, vid, tmp_path = seo_agent_with_video
    result = agent.generate_metadata(vid)

    prompt = result.get("thumbnail_prompt", "")
    assert isinstance(prompt, str)
    assert len(prompt) > 20, f"thumbnail_prompt too short: {prompt!r}"


# ---------------------------------------------------------------------------
# THMB-02/THMB-03: Thumbnail generated at 1280x720
# ---------------------------------------------------------------------------

def test_pillow_thumbnail_generated(seo_agent_with_video):
    """THMB-02/THMB-03: Thumbnail PNG exists at correct path and is 1280x720."""
    agent, vid, tmp_path = seo_agent_with_video
    agent.generate_metadata(vid)

    thumb_path = tmp_path / "test-channel" / "thumbnails" / "hidden-cost-of-ai-training.png"
    assert thumb_path.exists(), f"Thumbnail not found at {thumb_path}"

    from PIL import Image
    img = Image.open(thumb_path)
    assert img.size == (1280, 720), f"Expected 1280x720, got {img.size}"


# ---------------------------------------------------------------------------
# THMB-04: Thumbnail readability (text overlay creates visible contrast)
# ---------------------------------------------------------------------------

def test_thumbnail_font_size(seo_agent_with_video):
    """THMB-04: Thumbnail has visible text contrast (white pixels present)."""
    agent, vid, tmp_path = seo_agent_with_video
    agent.generate_metadata(vid)

    thumb_path = tmp_path / "test-channel" / "thumbnails" / "hidden-cost-of-ai-training.png"
    assert thumb_path.exists()

    from PIL import Image
    img = Image.open(thumb_path)
    # Resize to small proxy to check overall contrast
    small = img.resize((120, 68))
    grayscale = small.convert("L")
    pixels = list(grayscale.getdata())
    # Text overlay should create white-ish pixels (grayscale > 200)
    assert max(pixels) > 200, (
        f"No bright pixels found — text overlay may be missing (max pixel: {max(pixels)})"
    )


# ---------------------------------------------------------------------------
# THMB-05: Thumbnail output path and file size
# ---------------------------------------------------------------------------

def test_thumbnail_output_path(seo_agent_with_video):
    """THMB-05: Thumbnail file exists and is non-empty."""
    agent, vid, tmp_path = seo_agent_with_video
    agent.generate_metadata(vid)

    thumb_path = tmp_path / "test-channel" / "thumbnails" / "hidden-cost-of-ai-training.png"
    assert thumb_path.exists(), f"Thumbnail not found at {thumb_path}"
    assert thumb_path.stat().st_size > 0, "Thumbnail file is empty"


# ---------------------------------------------------------------------------
# D-11: Accent color mapping
# ---------------------------------------------------------------------------

def test_accent_color_mapping():
    """D-11: _get_accent_color returns correct color per keyword category."""
    assert _get_accent_color("crime in america") == (220, 38, 38), "Expected red for 'crime'"
    assert _get_accent_color("ai technology") == (59, 130, 246), "Expected blue for 'ai'"
    assert _get_accent_color("money finance") == (34, 197, 94), "Expected green for 'money'"
    assert _get_accent_color("random topic xyz") == ACCENT_COLORS["default"], (
        "Expected default purple for unknown keyword"
    )


# ---------------------------------------------------------------------------
# Integration: state advances to SEO_DONE
# ---------------------------------------------------------------------------

def test_state_advances_to_seo_done(seo_agent_with_video):
    """Integration: generate_metadata advances video state to SEO_DONE."""
    agent, vid, tmp_path = seo_agent_with_video
    agent.generate_metadata(vid)

    row = conn_from_agent = agent.conn.execute(
        "SELECT state FROM videos WHERE id=?", (vid,)
    ).fetchone()
    assert row["state"] == "SEO_DONE", f"Expected SEO_DONE, got {row['state']}"


# ---------------------------------------------------------------------------
# Tool schema validation
# ---------------------------------------------------------------------------

def test_tool_schema_has_required_fields():
    """SEO_THUMBNAIL_TOOL input_schema must declare all 7 required fields."""
    required = SEO_THUMBNAIL_TOOL["input_schema"]["required"]
    expected = [
        "title_a",
        "title_b",
        "description",
        "tags",
        "hashtags",
        "thumbnail_prompt",
        "thumbnail_text",
    ]
    for field in expected:
        assert field in required, f"Missing required field {field!r} in tool schema"


def test_invalid_metadata_raises_and_fails_seo(seo_agent_with_video, monkeypatch):
    """Weeks 3-4 item 7 (adapted): metadata failing the SeoMetadata schema raises
    and the video is advanced to FAILED_SEO instead of shipping bad metadata."""
    import pytest as _pytest

    agent, vid, tmp_path = seo_agent_with_video
    bad_fixture = {
        "tool_input": {
            "title_a": "x",
            "title_b": "y",
            "description": "d",
            "tags": ["a", "b"],                 # too few (<10)
            "hashtags": ["#AI", "#Tech"],       # only 2, and no #Shorts
            "thumbnail_prompt": "p",
            "thumbnail_text": "t",
        }
    }
    monkeypatch.setattr(agent, "_load_fixture", lambda: bad_fixture)

    with _pytest.raises(ValueError):
        agent.generate_metadata(vid)

    row = agent.conn.execute("SELECT state FROM videos WHERE id=?", (vid,)).fetchone()
    assert row["state"] == "FAILED_SEO"
