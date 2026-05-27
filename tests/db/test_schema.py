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
        "hook_evals",
        "judge_scores",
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


def test_eval_tables_exist():
    from ytagent.db.schema import init_db
    conn = init_db(":memory:")
    tables = {r["name"] for r in conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table'")}
    assert {"judge_scores", "hook_evals"} <= tables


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


def test_state_transitions_has_prompt_version(conn):
    cols = [r[1] for r in conn.execute(
        "PRAGMA table_info(state_transitions)"
    ).fetchall()]
    assert "prompt_version" in cols


def test_videos_has_verified_at(conn):
    cols = [r[1] for r in conn.execute(
        "PRAGMA table_info(videos)"
    ).fetchall()]
    assert "verified_at" in cols


def test_init_db_idempotent_on_already_migrated(tmp_path):
    """Running init_db() twice on the same file must not raise (no SQLite
    'duplicate column' error). The columns should still be present after the
    second call."""
    db_file = str(tmp_path / "idem.db")
    c1 = init_db(db_file)
    c1.close()
    c2 = init_db(db_file)  # must not raise
    cols_st = [r[1] for r in c2.execute(
        "PRAGMA table_info(state_transitions)"
    ).fetchall()]
    cols_v = [r[1] for r in c2.execute(
        "PRAGMA table_info(videos)"
    ).fetchall()]
    c2.close()
    assert "prompt_version" in cols_st
    assert "verified_at" in cols_v


def test_verified_at_and_error_kind_columns_exist():
    """Weeks 3-4: per-stage verified_at columns + error_kind taxonomy column."""
    from ytagent.db.schema import init_db
    conn = init_db(":memory:")
    vcols = {r["name"] for r in conn.execute("PRAGMA table_info(videos)")}
    assert {"script_verified_at", "seo_verified_at", "production_verified_at"} <= vcols
    tcols = {r["name"] for r in conn.execute("PRAGMA table_info(state_transitions)")}
    assert "error_kind" in tcols
