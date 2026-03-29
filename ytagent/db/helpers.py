import json
import sqlite3


def get_rating_averages(conn: sqlite3.Connection, channel_id: str, n: int = 10) -> dict | None:
    """Return rolling average of last N ratings for a channel, or None if no ratings exist."""
    row = conn.execute(
        """
        SELECT
            AVG(rating_hook)       AS avg_hook,
            AVG(rating_retention)  AS avg_retention,
            AVG(rating_uniqueness) AS avg_uniqueness,
            COUNT(*)               AS sample_size
        FROM (
            SELECT rating_hook, rating_retention, rating_uniqueness
            FROM video_ratings
            WHERE channel_id = ?
            ORDER BY ts DESC
            LIMIT ?
        )
        """,
        (channel_id, n),
    ).fetchone()
    if row is None or row["sample_size"] == 0:
        return None
    return dict(row)


def get_rejection_feedback(conn: sqlite3.Connection, video_id: int) -> dict | None:
    """Return the most recent rejection feedback for a video, or None if never rejected."""
    row = conn.execute(
        "SELECT requeue_to, issues, freetext FROM rejection_feedback "
        "WHERE video_id = ? ORDER BY ts DESC LIMIT 1",
        (video_id,),
    ).fetchone()
    if row is None:
        return None
    result = dict(row)
    if result["issues"]:
        result["issues"] = json.loads(result["issues"])
    return result
