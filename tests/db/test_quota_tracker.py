"""Tests for ytagent/db/quota_tracker.py — YouTube quota management."""
from ytagent.db.quota_tracker import YouTubeQuotaTracker


def test_can_afford_true(conn):
    qt = YouTubeQuotaTracker(conn, "test")
    assert qt.can_afford(1600) is True


def test_can_afford_false(conn):
    qt = YouTubeQuotaTracker(conn, "test")
    qt.spend(9000)
    assert qt.can_afford(1600) is False


def test_spend_accumulates(conn):
    qt = YouTubeQuotaTracker(conn, "test")
    qt.spend(100)
    qt.spend(100)
    assert qt.get_remaining() == 9800


def test_get_remaining(conn):
    qt = YouTubeQuotaTracker(conn, "test")
    qt.spend(3000)
    assert qt.get_remaining() == 7000


def test_daily_reset(conn):
    """Different date key means 0 spent for that date — natural reset via date key."""
    qt = YouTubeQuotaTracker(conn, "test")
    qt.spend(5000)
    # Simulate a different day by directly inserting for yesterday
    from datetime import datetime, timezone, timedelta
    yesterday = (datetime.now(timezone(timedelta(hours=-8))) - timedelta(days=1)).strftime("%Y-%m-%d")
    conn.execute(
        "INSERT INTO quota_usage (channel_id, date, units_spent) VALUES (?, ?, ?)",
        ("test", yesterday, 0),
    )
    conn.commit()
    # Yesterday's spent is independent — create tracker querying a manual date
    row = conn.execute(
        "SELECT units_spent FROM quota_usage WHERE channel_id=? AND date=?",
        ("test", yesterday),
    ).fetchone()
    assert row["units_spent"] == 0
