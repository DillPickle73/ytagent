import pytest
from pydantic import ValidationError

from ytagent.schemas import ScriptModel, SeoMetadata, ScrapedVideo, TopicQueue
from tests.agents.test_script import VALID_SCRIPT


def test_valid_script_passes():
    m = ScriptModel.model_validate(VALID_SCRIPT)
    assert m.hook_style == "shocking_stat"
    assert len(m.lines) == 5


def test_script_missing_lines_fails():
    bad = {**VALID_SCRIPT, "lines": []}
    with pytest.raises(ValidationError):
        ScriptModel.model_validate(bad)


def test_script_bad_enum_fails():
    bad = {**VALID_SCRIPT, "hook_style": "clickbait"}
    with pytest.raises(ValidationError):
        ScriptModel.model_validate(bad)


def test_script_ignores_extra_keys():
    m = ScriptModel.model_validate({**VALID_SCRIPT, "surprise": 1})
    assert m.topic_slug == VALID_SCRIPT["topic_slug"]


VALID_SEO = {
    "title_a": "The $50B Lie Nobody Talks About",
    "title_b": "How One Decision Bankrupted a Giant",
    "description": "A deep dive. Follow for more. #Shorts #AI #Money",
    "tags": [f"tag{i}" for i in range(15)],
    "hashtags": ["#Shorts", "#AI", "#Money"],
    "thumbnail_prompt": "dark cinematic boardroom",
    "thumbnail_text": "THE $50B LIE",
}


def test_valid_seo_passes():
    assert SeoMetadata.model_validate(VALID_SEO).tags[0] == "tag0"


def test_seo_missing_shorts_hashtag_fails():
    bad = {**VALID_SEO, "hashtags": ["#AI", "#Money", "#Tech"]}
    with pytest.raises(ValidationError):
        SeoMetadata.model_validate(bad)


def test_seo_wrong_hashtag_count_fails():
    bad = {**VALID_SEO, "hashtags": ["#Shorts", "#AI"]}
    with pytest.raises(ValidationError):
        SeoMetadata.model_validate(bad)


def test_scraped_video_drops_bad_view_count():
    with pytest.raises(ValidationError):
        ScrapedVideo.model_validate({"title": "x", "view_count": -5})


def test_topic_queue_partial_defaults_false():
    q = TopicQueue.model_validate(
        {"channel_id": "c", "generated_at": "now", "topics": []}
    )
    assert q.partial is False
