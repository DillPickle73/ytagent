import json
import sqlite3
from pathlib import Path


def load_script_artifact(channel_id: str, topic_slug: str) -> dict:
    """Read the script JSON a stage wrote, for the orchestrator validation gate."""
    return json.loads(Path(f"data/{channel_id}/scripts/{topic_slug}.json").read_text())


def load_metadata_artifact(channel_id: str, topic_slug: str) -> dict:
    """Read the SEO metadata JSON a stage wrote, for the validation gate."""
    return json.loads(Path(f"data/{channel_id}/metadata/{topic_slug}.json").read_text())


def production_output_path(channel_id: str, topic_slug: str) -> Path:
    """Path of the final rendered MP4 (matches production.py renders dir layout)."""
    return Path(f"data/{channel_id}/renders/{topic_slug}.mp4")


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


def record_judge_scores(conn, video_id, channel_id, scores) -> None:
    """Persist a JudgeScores dataclass for a video."""
    conn.execute(
        "INSERT INTO judge_scores "
        "(video_id, channel_id, model, hook, pacing, density, voice, cta, reasoning) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (video_id, channel_id, scores.model, scores.hook, scores.pacing,
         scores.density, scores.voice, scores.cta, scores.reasoning),
    )
    conn.commit()


def record_hook_eval(conn, video_id, channel_id, candidates, winner_idx, reasoning, model) -> None:
    conn.execute(
        "INSERT INTO hook_evals "
        "(video_id, channel_id, candidates, winner_idx, reasoning, model) "
        "VALUES (?, ?, ?, ?, ?, ?)",
        (video_id, channel_id, json.dumps(candidates), winner_idx, reasoning, model),
    )
    conn.commit()


def get_judged_video_ids(conn, channel_id) -> set:
    """Video ids that already have a judge score (so sampling doesn't re-grade)."""
    rows = conn.execute(
        "SELECT DISTINCT video_id FROM judge_scores WHERE channel_id = ?",
        (channel_id,),
    ).fetchall()
    return {r["video_id"] for r in rows}


def get_judge_vs_human(conn, channel_id) -> list[dict]:
    """Per-video pairing of judge hook score (1-5, scaled to 10) vs human hook
    rating (1-10), for videos that have both. For correlation/spot-checks."""
    rows = conn.execute(
        "SELECT j.video_id, j.hook AS judge_hook, r.rating_hook AS human_hook "
        "FROM judge_scores j JOIN video_ratings r ON r.video_id = j.video_id "
        "WHERE j.channel_id = ?",
        (channel_id,),
    ).fetchall()
    return [
        {"video_id": r["video_id"],
         "judge_hook_10": r["judge_hook"] * 2,   # 1-5 → 2-10 scale
         "human_hook": r["human_hook"]}
        for r in rows
    ]
