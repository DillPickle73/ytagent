"""Comprehensive unit tests for ResearchAgent and all helper functions.

Covers all RSCH-* requirements. No network I/O — all external calls are
monkeypatched. Uses in-memory SQLite for DB tests and tmp_path for file
output tests.
"""

import json
import os
import sqlite3
from datetime import datetime, timedelta
from pathlib import Path

import pytest

from ytagent.agents.research import (
    STOPWORDS,
    ResearchAgent,
    compute_view_velocity,
    extract_keywords,
    fetch_trends,
    is_duplicate,
    normalize_channel_url,
    score_topic,
    search_youtube_api,
    search_youtube_ytdlp,
)
from ytagent.config.models import AppConfig
from ytagent.db.schema import init_db

# ---------------------------------------------------------------------------
# Test fixtures / shared constants
# ---------------------------------------------------------------------------

FAKE_VIDEOS = [
    {
        "title": "The Hidden Cost of AI Training Data",
        "view_count": 500_000,
        "upload_date": (datetime.utcnow() - timedelta(days=5)).strftime("%Y%m%d"),
        "video_id": "abc123",
        "channel": "TechChannel",
    },
    {
        "title": "How Billionaires Avoid Paying Taxes",
        "view_count": 300_000,
        "upload_date": (datetime.utcnow() - timedelta(days=10)).strftime("%Y%m%d"),
        "video_id": "def456",
        "channel": "FinanceChannel",
    },
    {
        "title": "Financial Crime Exposed Wall Street",
        "view_count": 200_000,
        "upload_date": (datetime.utcnow() - timedelta(days=8)).strftime("%Y%m%d"),
        "video_id": "ghi789",
        "channel": "InvestChannel",
    },
    {
        "title": "AI Disruption Investment Strategies",
        "view_count": 150_000,
        "upload_date": (datetime.utcnow() - timedelta(days=15)).strftime("%Y%m%d"),
        "video_id": "jkl012",
        "channel": "TechChannel",
    },
    {
        "title": "Crypto Fraud Scandal Money Psychology",
        "view_count": 80_000,
        "upload_date": (datetime.utcnow() - timedelta(days=20)).strftime("%Y%m%d"),
        "video_id": "mno345",
        "channel": "CryptoChannel",
    },
]


@pytest.fixture(autouse=True)
def force_mock_mode(monkeypatch):
    """Force mock mode so agents never hit the live LM Studio endpoint."""
    monkeypatch.setenv("YTAGENT_MOCK", "1")


@pytest.fixture
def mem_conn():
    return init_db(":memory:")


@pytest.fixture
def app_config():
    return AppConfig()


# ---------------------------------------------------------------------------
# extract_keywords tests (RSCH-01 helpers)
# ---------------------------------------------------------------------------


def test_extract_keywords():
    """Keywords extracted from title; stopwords and short words excluded."""
    result = extract_keywords("The Hidden Cost of AI Training")
    assert "hidden" in result
    assert "cost" in result
    assert "training" in result
    # Stopwords removed
    assert "the" not in result
    assert "of" not in result


def test_extract_keywords_max():
    """max_keywords parameter limits returned list length."""
    text = "artificial intelligence machine learning deep neural network training data"
    result = extract_keywords(text, max_keywords=3)
    assert len(result) == 3


def test_extract_keywords_stopwords_excluded():
    """STOPWORDS set filters common function words."""
    result = extract_keywords("is are was were have has")
    assert result == []


def test_extract_keywords_short_words_excluded():
    """Words of 3 chars or fewer are excluded."""
    result = extract_keywords("AI is big now for us")
    # "big" and "now" are 3 chars or fewer; "for" is a stopword
    # All words are <= 3 chars or stopwords
    assert result == []


# ---------------------------------------------------------------------------
# normalize_channel_url tests
# ---------------------------------------------------------------------------


def test_normalize_channel_url_handle():
    """@handle URL gets /videos appended."""
    result = normalize_channel_url("https://youtube.com/@MKBHD")
    assert result.endswith("/videos")
    assert result == "https://youtube.com/@MKBHD/videos"


def test_normalize_channel_url_already_has_videos():
    """URL already ending with /videos is unchanged."""
    url = "https://youtube.com/@MKBHD/videos"
    result = normalize_channel_url(url)
    assert result == url


def test_normalize_channel_url_trailing_slash():
    """Trailing slash is stripped before appending /videos."""
    result = normalize_channel_url("https://youtube.com/@MKBHD/")
    assert result == "https://youtube.com/@MKBHD/videos"


# ---------------------------------------------------------------------------
# compute_view_velocity tests (RSCH-02 partial)
# ---------------------------------------------------------------------------


def test_compute_view_velocity():
    """Views per day computed correctly for a 10-day-old video."""
    upload_date = (datetime.utcnow() - timedelta(days=10)).strftime("%Y%m%d")
    video = {"view_count": 10000, "upload_date": upload_date}
    velocity = compute_view_velocity(video)
    assert velocity == pytest.approx(1000.0, rel=0.01)


def test_compute_view_velocity_same_day():
    """Upload date = today floors days at 1, no ZeroDivisionError."""
    today = datetime.utcnow().strftime("%Y%m%d")
    video = {"view_count": 5000, "upload_date": today}
    velocity = compute_view_velocity(video)
    assert velocity == pytest.approx(5000.0)


def test_compute_view_velocity_no_date():
    """Missing upload_date returns 0.0."""
    video = {"view_count": 1000, "upload_date": ""}
    velocity = compute_view_velocity(video)
    assert velocity == 0.0


# ---------------------------------------------------------------------------
# score_topic tests (RSCH-03)
# ---------------------------------------------------------------------------


def test_scoring_formula():
    """Known inputs produce a score in the (0, 1] range."""
    score, breakdown = score_topic(
        trend_velocity_raw=50.0,
        view_velocity_raw=1000.0,
        max_view_velocity=5000.0,
        is_content_gap=False,
        has_cpm_keyword=False,
        breakout_ratio=1.0,
    )
    assert 0 < score <= 1.0
    assert set(breakdown.keys()) == {
        "trend_velocity",
        "competitor_view_count",
        "content_gap",
        "cpm_boost",
        "breakout_score",
    }


def test_scoring_breakout_clamp():
    """breakout_ratio=5.0 clamps at 3x so breakout component <= 0.10."""
    score, breakdown = score_topic(
        trend_velocity_raw=0.0,
        view_velocity_raw=0.0,
        max_view_velocity=1.0,
        is_content_gap=False,
        has_cpm_keyword=False,
        breakout_ratio=5.0,
    )
    # breakout_score weight is 0.10; clamped at 3.0/3.0 = 1.0 -> 0.10 * 1.0 = 0.10
    assert breakdown["breakout_score"] <= 0.10


def test_scoring_content_gap():
    """is_content_gap=True adds 0.20 to the score relative to False."""
    score_no_gap, _ = score_topic(0.0, 0.0, 1.0, False, False, 0.0)
    score_with_gap, breakdown = score_topic(0.0, 0.0, 1.0, True, False, 0.0)
    assert breakdown["content_gap"] == pytest.approx(0.20)
    assert score_with_gap == pytest.approx(score_no_gap + 0.20, rel=0.001)


def test_scoring_cpm_boost():
    """has_cpm_keyword=True adds 0.15 to the score relative to False."""
    score_no_cpm, _ = score_topic(0.0, 0.0, 1.0, False, False, 0.0)
    score_with_cpm, breakdown = score_topic(0.0, 0.0, 1.0, False, True, 0.0)
    assert breakdown["cpm_boost"] == pytest.approx(0.15)
    assert score_with_cpm == pytest.approx(score_no_cpm + 0.15, rel=0.001)


def test_scoring_zero_inputs():
    """All-zero inputs produce score of 0.0."""
    score, breakdown = score_topic(0.0, 0.0, 1.0, False, False, 0.0)
    assert score == 0.0


# ---------------------------------------------------------------------------
# is_duplicate tests (RSCH-05)
# ---------------------------------------------------------------------------


def _insert_topic_history(conn, channel_id, keywords, days_ago):
    """Helper: insert a topic_history row with the given keywords."""
    published_at = (datetime.utcnow() - timedelta(days=days_ago)).strftime("%Y-%m-%d")
    conn.execute(
        "INSERT INTO topic_history (channel_id, topic_slug, published_at, keywords) "
        "VALUES (?, ?, ?, ?)",
        (channel_id, "test-topic", published_at, json.dumps(keywords)),
    )
    conn.commit()


def test_deduplication(mem_conn):
    """Topic with >60% keyword overlap within 90 days is detected as duplicate."""
    _insert_topic_history(
        mem_conn, "ch1", ["hidden", "cost", "training", "data", "model"], days_ago=10
    )
    result = is_duplicate(
        mem_conn,
        ["hidden", "cost", "training", "neural", "model"],
        "ch1",
    )
    assert result is True


def test_dedup_90day_expiry(mem_conn):
    """Topic published 91+ days ago is NOT considered a duplicate."""
    _insert_topic_history(
        mem_conn, "ch1", ["hidden", "cost", "training", "data", "model"], days_ago=91
    )
    result = is_duplicate(
        mem_conn,
        ["hidden", "cost", "training", "neural", "model"],
        "ch1",
    )
    assert result is False


def test_dedup_low_overlap(mem_conn):
    """Topic with <60% keyword overlap is NOT a duplicate."""
    _insert_topic_history(
        mem_conn, "ch1", ["stock", "market", "crash", "recession", "panic"], days_ago=10
    )
    result = is_duplicate(
        mem_conn,
        ["hidden", "cost", "training", "neural", "model"],
        "ch1",
    )
    assert result is False


def test_dedup_different_channel(mem_conn):
    """Duplicate check is scoped per channel — same topic on different channel is not a dup."""
    _insert_topic_history(
        mem_conn, "ch1", ["hidden", "cost", "training", "data", "model"], days_ago=5
    )
    result = is_duplicate(
        mem_conn,
        ["hidden", "cost", "training", "data", "model"],
        "ch2",  # different channel
    )
    assert result is False


# ---------------------------------------------------------------------------
# ResearchAgent mock mode tests (RSCH-04, RSCH-06)
# ---------------------------------------------------------------------------


def test_mock_mode(mem_conn, app_config, monkeypatch, tmp_path):
    """ResearchAgent with no API key returns fixture data with topics list."""
    monkeypatch.chdir(tmp_path)
    agent = ResearchAgent(conn=mem_conn, config=app_config, channel_id="test")
    assert agent._mock is True
    result = agent.run()
    assert isinstance(result, dict)
    assert "topics" in result
    assert isinstance(result["topics"], list)


def test_mock_writes_queue_file(mem_conn, app_config, monkeypatch, tmp_path):
    """Mock run creates data/{channel_id}/topic_queue.json."""
    monkeypatch.chdir(tmp_path)
    agent = ResearchAgent(conn=mem_conn, config=app_config, channel_id="test")
    agent.run()
    queue_file = tmp_path / "data" / "test" / "topic_queue.json"
    assert queue_file.exists(), f"topic_queue.json not found at {queue_file}"


def test_queue_output_structure(mem_conn, app_config, monkeypatch, tmp_path):
    """Topics list sorted by score desc; each topic has required fields."""
    monkeypatch.chdir(tmp_path)
    agent = ResearchAgent(conn=mem_conn, config=app_config, channel_id="test")
    result = agent.run()
    topics = result["topics"]
    assert len(topics) > 0
    # Check required fields in first topic
    topic = topics[0]
    for field in ("rank", "title", "score", "score_breakdown", "keywords", "source"):
        assert field in topic, f"Missing field: {field}"
    # Verify sorted by score descending
    scores = [t["score"] for t in topics]
    assert scores == sorted(scores, reverse=True)


def test_mock_channel_id_in_output(mem_conn, app_config, monkeypatch, tmp_path):
    """Mock mode returns fixture dict (static), which contains channel_id key."""
    monkeypatch.chdir(tmp_path)
    agent = ResearchAgent(conn=mem_conn, config=app_config, channel_id="mychannel")
    result = agent.run()
    # Mock mode returns the fixture JSON as-is; channel_id key must be present
    assert "channel_id" in result


# ---------------------------------------------------------------------------
# search_youtube_api stub test (RSCH-06 fallback chain)
# ---------------------------------------------------------------------------


def test_youtube_api_stub(monkeypatch):
    """search_youtube_api returns [] when no YOUTUBE_API_KEY set."""
    monkeypatch.delenv("YOUTUBE_API_KEY", raising=False)
    result = search_youtube_api("artificial intelligence")
    assert result == []


# ---------------------------------------------------------------------------
# Competitor scraping and trend fallback tests (RSCH-01, RSCH-02)
# ---------------------------------------------------------------------------


def test_competitor_scrape_mock(mem_conn, monkeypatch, tmp_path):
    """With scraped competitor data, top 20 videos by velocity become candidates."""
    monkeypatch.chdir(tmp_path)

    # Config with at least one competitor channel so scraping is triggered
    config = AppConfig(
        competitors={"channels": ["https://youtube.com/@TechChannel"]},
        research={"top_n": 10},
    )

    monkeypatch.setattr(
        "ytagent.agents.research.scrape_channel_videos",
        lambda url, days=30: FAKE_VIDEOS,
    )
    monkeypatch.setattr(
        "ytagent.agents.research.fetch_trends",
        lambda keywords, timeout_s=10: [],
    )
    monkeypatch.setattr(
        "ytagent.agents.research.search_youtube_ytdlp",
        lambda query, max_results=10: [],
    )

    # Force non-mock mode by manually setting _mock=False
    agent = ResearchAgent(conn=mem_conn, config=config, channel_id="scrape-test")
    agent._mock = False
    result = agent.run()

    assert "topics" in result
    # Should have candidates derived from FAKE_VIDEOS
    titles = [t["title"] for t in result["topics"]]
    assert len(titles) > 0


def test_trend_fallback(mem_conn, monkeypatch, tmp_path):
    """When fetch_trends returns [], search_youtube_ytdlp is called as fallback."""
    monkeypatch.chdir(tmp_path)

    ytdlp_called = []

    def fake_ytdlp(query, max_results=10):
        ytdlp_called.append(query)
        return [
            {
                "title": f"Trending topic about {query}",
                "view_count": 50000,
                "upload_date": (datetime.utcnow() - timedelta(days=3)).strftime("%Y%m%d"),
            }
        ]

    config = AppConfig(
        competitors={"channels": ["https://youtube.com/@TechChannel"]},
    )

    monkeypatch.setattr(
        "ytagent.agents.research.scrape_channel_videos",
        lambda url, days=30: FAKE_VIDEOS,
    )
    monkeypatch.setattr(
        "ytagent.agents.research.fetch_trends",
        lambda keywords, timeout_s=10: [],
    )
    monkeypatch.setattr("ytagent.agents.research.search_youtube_ytdlp", fake_ytdlp)

    agent = ResearchAgent(conn=mem_conn, config=config, channel_id="fallback-test")
    agent._mock = False
    agent.run()

    assert len(ytdlp_called) > 0, "search_youtube_ytdlp was never called"


def test_pytrends_failure_logged(caplog, monkeypatch):
    """fetch_trends returns [] gracefully when pytrends raises an exception."""
    import logging

    def broken_pytrends(*args, **kwargs):
        raise RuntimeError("pytrends connection refused")

    monkeypatch.setattr(
        "ytagent.agents.research.fetch_trends",
        lambda keywords, timeout_s=10: [],
    )

    # Test that fetch_trends itself handles exceptions internally
    # We test by patching the TrendReq inside fetch_trends
    try:
        from pytrends.request import TrendReq  # noqa: F401
        pytrends_available = True
    except ImportError:
        pytrends_available = False

    if pytrends_available:
        monkeypatch.setattr(
            "pytrends.request.TrendReq.__init__",
            lambda self, *args, **kwargs: (_ for _ in ()).throw(
                RuntimeError("simulated failure")
            ),
        )

    # fetch_trends should always return [] and never raise
    result = fetch_trends(["ai", "finance", "crypto"])
    assert result == []


# ---------------------------------------------------------------------------
# Schema test (RSCH-04)
# ---------------------------------------------------------------------------


def test_topic_history_has_keywords(mem_conn):
    """init_db creates topic_history table with keywords column."""
    columns = [
        row[1]
        for row in mem_conn.execute(
            "PRAGMA table_info(topic_history)"
        ).fetchall()
    ]
    assert "keywords" in columns, f"keywords column missing; found: {columns}"


def test_topic_history_has_video_id(mem_conn):
    """init_db creates topic_history table with video_id FK column."""
    columns = [
        row[1]
        for row in mem_conn.execute(
            "PRAGMA table_info(topic_history)"
        ).fetchall()
    ]
    assert "video_id" in columns, f"video_id column missing; found: {columns}"


# ---------------------------------------------------------------------------
# Edge case / robustness tests
# ---------------------------------------------------------------------------


def test_empty_queue_when_no_competitors(mem_conn, app_config, monkeypatch, tmp_path):
    """When no competitor channels configured and scraping returns nothing, empty queue returned."""
    monkeypatch.chdir(tmp_path)

    # Empty out channels list
    app_config.competitors.channels = []

    agent = ResearchAgent(conn=mem_conn, config=app_config, channel_id="empty-test")
    agent._mock = False
    result = agent.run()

    assert result["topics"] == []
    assert result["channel_id"] == "empty-test"


def test_dedup_empty_keywords(mem_conn):
    """is_duplicate returns False when topic_keywords list is empty."""
    _insert_topic_history(mem_conn, "ch1", ["finance", "money"], days_ago=5)
    result = is_duplicate(mem_conn, [], "ch1")
    assert result is False


# ---------------------------------------------------------------------------
# Weeks 3-4 reliability layer: record validation, partial flag, fan-out cap
# ---------------------------------------------------------------------------


def test_scrape_drops_malformed_records(monkeypatch):
    """Item 4: scrape_channel_videos drops records that fail ScrapedVideo
    validation (e.g. negative view_count) instead of passing them downstream."""
    from unittest.mock import MagicMock

    info = {"entries": [
        {"title": "Good Video", "view_count": 1000, "upload_date": "", "id": "g1", "uploader": "Ch"},
        {"title": "Bad Video", "view_count": -5, "upload_date": "", "id": "b1", "uploader": "Ch"},
    ]}
    ydl_instance = MagicMock()
    ydl_instance.__enter__ = MagicMock(return_value=ydl_instance)
    ydl_instance.__exit__ = MagicMock(return_value=False)
    ydl_instance.extract_info = MagicMock(return_value=info)
    monkeypatch.setitem(
        __import__("sys").modules, "yt_dlp",
        MagicMock(YoutubeDL=MagicMock(return_value=ydl_instance)),
    )

    from ytagent.agents.research import scrape_channel_videos
    out = scrape_channel_videos("https://youtube.com/@Ch")
    assert len(out) == 1
    assert out[0]["title"] == "Good Video"


def test_run_marks_partial_when_no_competitors(mem_conn, app_config, monkeypatch, tmp_path):
    """Item 5: an empty queue (no competitor videos) is flagged partial=True."""
    monkeypatch.chdir(tmp_path)
    app_config.competitors.channels = ["https://youtube.com/@Ch"]
    monkeypatch.setattr(
        "ytagent.agents.research.scrape_channel_videos",
        lambda url, days=30: [],
    )
    agent = ResearchAgent(conn=mem_conn, config=app_config, channel_id="partial-test")
    agent._mock = False
    result = agent.run()
    assert result["topics"] == []
    assert result["partial"] is True


def test_search_fanout_capped(mem_conn, monkeypatch, tmp_path):
    """Item 5: the fallback search fan-out stops at max_search_calls."""
    monkeypatch.chdir(tmp_path)
    config = AppConfig(
        competitors={"channels": ["https://youtube.com/@TechChannel"]},
        research={"max_search_calls": 2},
    )
    ytdlp_calls = []

    monkeypatch.setattr(
        "ytagent.agents.research.scrape_channel_videos",
        lambda url, days=30: FAKE_VIDEOS,
    )
    monkeypatch.setattr(
        "ytagent.agents.research.fetch_trends",
        lambda keywords, timeout_s=10: [],
    )
    monkeypatch.setattr(
        "ytagent.agents.research.search_youtube_ytdlp",
        lambda query, max_results=5: ytdlp_calls.append(query) or [],
    )

    agent = ResearchAgent(conn=mem_conn, config=config, channel_id="cap-test")
    agent._mock = False
    agent.run()

    assert len(ytdlp_calls) == 2, f"expected fan-out capped at 2, got {len(ytdlp_calls)}"
