"""Research-stage eval (Week 5). Deterministic — exercises scoring, dedup, the
fan-out cap, and the partial flag against controlled inputs. Run: pytest -m eval."""
import pytest

from ytagent.agents.research import (
    score_topic, extract_keywords, is_duplicate, compute_view_velocity,
    ResearchAgent,
)
from ytagent.config.models import AppConfig
from ytagent.db.schema import init_db

pytestmark = pytest.mark.eval


def test_score_monotonic_in_trend_velocity():
    low, _ = score_topic(10, 100, 1000, False, False, 1.0)
    high, _ = score_topic(90, 100, 1000, False, False, 1.0)
    assert high > low


def test_score_breakdown_weights_sum_to_total():
    total, bd = score_topic(50, 100, 1000, True, True, 2.0)
    assert abs(sum(bd.values()) - total) < 1e-6


def test_content_gap_adds_weight():
    no_gap, _ = score_topic(50, 100, 1000, False, False, 1.0)
    gap, _ = score_topic(50, 100, 1000, True, False, 1.0)
    assert gap > no_gap


def test_cpm_boost_adds_weight():
    plain, _ = score_topic(50, 100, 1000, False, False, 1.0)
    cpm, _ = score_topic(50, 100, 1000, False, True, 1.0)
    assert cpm > plain


def test_breakout_clamped_at_3x():
    a, _ = score_topic(50, 100, 1000, False, False, 3.0)
    b, _ = score_topic(50, 100, 1000, False, False, 9.0)
    assert a == b


def test_keywords_drop_stopwords_and_short():
    kws = extract_keywords("The big shocking truth about AI and the economy")
    assert "the" not in kws and "ai" not in kws  # <=3 chars dropped
    assert "shocking" in kws


def test_view_velocity_floors_days_at_one():
    from datetime import datetime
    today = datetime.utcnow().strftime("%Y%m%d")
    assert compute_view_velocity({"upload_date": today, "view_count": 500}) == 500


def test_dedup_flags_high_overlap():
    conn = init_db(":memory:")
    conn.execute(
        "INSERT INTO topic_history (channel_id, topic_slug, published_at, keywords) "
        "VALUES (?,?,?,?)",
        ("c", "old", "2099-01-01", '["ai","water","cost","training","gpt"]'),
    )
    conn.commit()
    assert is_duplicate(conn, ["ai", "water", "cost", "training", "gpt"], "c") is True


def test_dedup_passes_distinct_topic():
    conn = init_db(":memory:")
    assert is_duplicate(conn, ["sneakers", "resale", "market"], "c") is False


def test_empty_competitors_yields_partial(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    cfg = AppConfig()
    cfg.competitors.channels = ["https://youtube.com/@X"]
    monkeypatch.setattr("ytagent.agents.research.scrape_channel_videos", lambda u, days=30: [])
    agent = ResearchAgent(conn=init_db(":memory:"), config=cfg, channel_id="r")
    agent._mock = False
    q = agent.run()
    assert q["topics"] == [] and q["partial"] is True
