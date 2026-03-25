import sqlite3
from datetime import datetime, timezone, timedelta

PT_OFFSET = timedelta(hours=-8)  # PST approximation (UTC-8). Daylight saving ignored.
DAILY_LIMIT = 10_000


def _today_pt() -> str:
    """Return today's date in Pacific Time as YYYY-MM-DD."""
    return datetime.now(timezone(PT_OFFSET)).strftime("%Y-%m-%d")


class YouTubeQuotaTracker:
    """Track YouTube Data API v3 quota usage per channel per day.

    Uses a SQLite-backed quota_usage table. The daily limit resets at
    midnight Pacific Time (UTC-8 fixed offset; daylight saving ignored).
    """

    def __init__(
        self,
        conn: sqlite3.Connection,
        channel_id: str = "default",
        daily_limit: int = DAILY_LIMIT,
    ) -> None:
        self.conn = conn
        self.channel_id = channel_id
        self.daily_limit = daily_limit

    def _today_pt(self) -> str:
        return _today_pt()

    def _get_spent(self) -> int:
        today = self._today_pt()
        row = self.conn.execute(
            "SELECT units_spent FROM quota_usage WHERE channel_id=? AND date=?",
            (self.channel_id, today),
        ).fetchone()
        return row["units_spent"] if row else 0

    def can_afford(self, units: int) -> bool:
        """Return True if spending `units` would not exceed the daily limit."""
        return self._get_spent() + units <= self.daily_limit

    def spend(self, units: int) -> None:
        """Record `units` of quota spent for today. Uses upsert pattern."""
        today = self._today_pt()
        self.conn.execute(
            """
            INSERT INTO quota_usage (channel_id, date, units_spent)
            VALUES (?, ?, ?)
            ON CONFLICT(channel_id, date) DO UPDATE SET
                units_spent = units_spent + excluded.units_spent
            """,
            (self.channel_id, today, units),
        )
        self.conn.commit()

    def get_remaining(self) -> int:
        """Return how many quota units remain for today."""
        return max(0, self.daily_limit - self._get_spent())
