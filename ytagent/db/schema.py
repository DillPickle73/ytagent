import sqlite3
from pathlib import Path

CREATE_VIDEOS = """
CREATE TABLE IF NOT EXISTS videos (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    channel_id  TEXT    NOT NULL DEFAULT 'default',
    topic_slug  TEXT    NOT NULL,
    state       TEXT    NOT NULL DEFAULT 'QUEUED',
    retry_count INTEGER NOT NULL DEFAULT 0,
    error       TEXT,
    selected_title TEXT,
    created_at  TEXT    NOT NULL DEFAULT (datetime('now')),
    updated_at  TEXT    NOT NULL DEFAULT (datetime('now'))
)"""

CREATE_STATE_TRANSITIONS = """
CREATE TABLE IF NOT EXISTS state_transitions (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    video_id    INTEGER NOT NULL,
    channel_id  TEXT    NOT NULL,
    from_state  TEXT    NOT NULL,
    to_state    TEXT    NOT NULL,
    error       TEXT,
    ts          TEXT    NOT NULL DEFAULT (datetime('now')),
    FOREIGN KEY (video_id) REFERENCES videos(id)
)"""

CREATE_STRUCTURE_LOG = """
CREATE TABLE IF NOT EXISTS structure_log (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    channel_id  TEXT    NOT NULL DEFAULT 'default',
    video_id    INTEGER,
    hook_style  TEXT,
    narrative   TEXT,
    ts          TEXT    NOT NULL DEFAULT (datetime('now'))
)"""

CREATE_METRICS = """
CREATE TABLE IF NOT EXISTS metrics (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    channel_id  TEXT    NOT NULL DEFAULT 'default',
    video_id    INTEGER,
    metric_name TEXT    NOT NULL,
    value       REAL,
    ts          TEXT    NOT NULL DEFAULT (datetime('now'))
)"""

CREATE_TOPIC_HISTORY = """
CREATE TABLE IF NOT EXISTS topic_history (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    channel_id   TEXT    NOT NULL DEFAULT 'default',
    topic_slug   TEXT    NOT NULL,
    published_at TEXT,
    keywords     TEXT,
    video_id     INTEGER REFERENCES videos(id)
)"""

CREATE_QUOTA_USAGE = """
CREATE TABLE IF NOT EXISTS quota_usage (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    channel_id  TEXT    NOT NULL DEFAULT 'default',
    date        TEXT    NOT NULL,
    units_spent INTEGER NOT NULL DEFAULT 0,
    UNIQUE(channel_id, date)
)"""

CREATE_VISUAL_LOG = """
CREATE TABLE IF NOT EXISTS visual_log (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    channel_id  TEXT    NOT NULL DEFAULT 'default',
    video_id    INTEGER,
    template_type TEXT  NOT NULL,
    ts          TEXT    NOT NULL DEFAULT (datetime('now')),
    FOREIGN KEY (video_id) REFERENCES videos(id)
)"""

CREATE_VIDEO_RATINGS = """
CREATE TABLE IF NOT EXISTS video_ratings (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    video_id         INTEGER NOT NULL REFERENCES videos(id),
    channel_id       TEXT    NOT NULL,
    rating_hook      INTEGER NOT NULL CHECK (rating_hook BETWEEN 1 AND 10),
    rating_retention INTEGER NOT NULL CHECK (rating_retention BETWEEN 1 AND 10),
    rating_uniqueness INTEGER NOT NULL CHECK (rating_uniqueness BETWEEN 1 AND 10),
    ts               TEXT    NOT NULL DEFAULT (datetime('now'))
)"""

CREATE_REJECTION_FEEDBACK = """
CREATE TABLE IF NOT EXISTS rejection_feedback (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    video_id   INTEGER NOT NULL REFERENCES videos(id),
    channel_id TEXT    NOT NULL,
    requeue_to TEXT    NOT NULL,
    issues     TEXT,
    freetext   TEXT,
    ts         TEXT    NOT NULL DEFAULT (datetime('now'))
)"""

CREATE_JUDGE_SCORES = """
CREATE TABLE IF NOT EXISTS judge_scores (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    video_id   INTEGER NOT NULL REFERENCES videos(id),
    channel_id TEXT    NOT NULL,
    model      TEXT    NOT NULL,
    hook       INTEGER NOT NULL CHECK (hook    BETWEEN 1 AND 5),
    pacing     INTEGER NOT NULL CHECK (pacing  BETWEEN 1 AND 5),
    density    INTEGER NOT NULL CHECK (density BETWEEN 1 AND 5),
    voice      INTEGER NOT NULL CHECK (voice   BETWEEN 1 AND 5),
    cta        INTEGER NOT NULL CHECK (cta     BETWEEN 1 AND 5),
    reasoning  TEXT,
    ts         TEXT    NOT NULL DEFAULT (datetime('now'))
)"""

CREATE_HOOK_EVALS = """
CREATE TABLE IF NOT EXISTS hook_evals (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    video_id   INTEGER REFERENCES videos(id),
    channel_id TEXT    NOT NULL,
    candidates TEXT    NOT NULL,   -- JSON array of hook strings
    winner_idx INTEGER NOT NULL,
    reasoning  TEXT,
    model      TEXT,
    ts         TEXT    NOT NULL DEFAULT (datetime('now'))
)"""


def init_db(db_path: str = "data/ytagent.db") -> sqlite3.Connection:
    """Initialize SQLite database with all tables and WAL mode enabled.

    Idempotent: running against an already-initialized DB is a no-op. Schema
    additions use ALTER TABLE wrapped in OperationalError-swallow because
    SQLite has no ADD COLUMN IF NOT EXISTS.
    """
    if db_path != ":memory:":
        Path(db_path).parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db_path, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    for stmt in [
        CREATE_VIDEOS,
        CREATE_STATE_TRANSITIONS,
        CREATE_STRUCTURE_LOG,
        CREATE_METRICS,
        CREATE_TOPIC_HISTORY,
        CREATE_QUOTA_USAGE,
        CREATE_VISUAL_LOG,
        CREATE_VIDEO_RATINGS,
        CREATE_REJECTION_FEEDBACK,
        CREATE_JUDGE_SCORES,
        CREATE_HOOK_EVALS,
    ]:
        conn.execute(stmt)
    # Week 1 observability migrations. SQLite has no ADD COLUMN IF NOT EXISTS,
    # so we ALTER and swallow only the "duplicate column" OperationalError —
    # any other failure (locked DB, missing table, syntax) re-raises so real
    # bugs aren't masked by the idempotency dance.
    for ddl in (
        "ALTER TABLE state_transitions ADD COLUMN prompt_version TEXT",
        "ALTER TABLE videos ADD COLUMN verified_at TEXT",
        # Weeks 3-4 reliability layer: structured error taxonomy + per-stage
        # verification gate (Harnesses.md §3/§4, Architecture Verdict §2).
        "ALTER TABLE state_transitions ADD COLUMN error_kind TEXT",
        "ALTER TABLE videos ADD COLUMN script_verified_at TEXT",
        "ALTER TABLE videos ADD COLUMN seo_verified_at TEXT",
        "ALTER TABLE videos ADD COLUMN production_verified_at TEXT",
    ):
        try:
            conn.execute(ddl)
        except sqlite3.OperationalError as e:
            if "duplicate column name" not in str(e).lower():
                raise
    conn.commit()
    return conn
