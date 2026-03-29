"""Tests for ytagent/db/schema.py — DB initialization and table structure."""
from ytagent.db.schema import init_db


def test_init_db_creates_all_tables(conn):
    tables = [
        r[0]
        for r in conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name"
        ).fetchall()
    ]
    expected = [
        "metrics",
        "quota_usage",
        "rejection_feedback",
        "state_transitions",
        "structure_log",
        "topic_history",
        "video_ratings",
        "videos",
        "visual_log",
    ]
    assert tables == expected


def test_channel_id_columns(conn):
    for table in [
        "videos",
        "state_transitions",
        "structure_log",
        "metrics",
        "topic_history",
        "quota_usage",
    ]:
        cols = [r[1] for r in conn.execute(f"PRAGMA table_info({table})").fetchall()]
        assert "channel_id" in cols, f"{table} missing channel_id"


def test_wal_mode(tmp_path):
    # WAL mode only applies to file-based DBs; :memory: always reports 'memory'
    db_file = str(tmp_path / "test.db")
    file_conn = init_db(db_file)
    mode = file_conn.execute("PRAGMA journal_mode").fetchone()[0]
    file_conn.close()
    assert mode == "wal"
