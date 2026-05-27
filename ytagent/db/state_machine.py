import sqlite3
from datetime import datetime
from enum import Enum


class PipelineState(str, Enum):
    QUEUED            = "QUEUED"
    SCRIPTED          = "SCRIPTED"
    PRODUCED          = "PRODUCED"
    SEO_DONE          = "SEO_DONE"
    PENDING_APPROVAL  = "PENDING_APPROVAL"
    APPROVED          = "APPROVED"
    REJECTED          = "REJECTED"
    DISCARDED         = "DISCARDED"
    FAILED_SCRIPT     = "FAILED_SCRIPT"
    FAILED_PRODUCTION = "FAILED_PRODUCTION"
    FAILED_SEO        = "FAILED_SEO"


TRANSITIONS: dict[PipelineState, list[PipelineState]] = {
    PipelineState.QUEUED:           [PipelineState.SCRIPTED, PipelineState.FAILED_SCRIPT],
    PipelineState.SCRIPTED:         [PipelineState.SEO_DONE, PipelineState.FAILED_SEO],
    PipelineState.SEO_DONE:         [PipelineState.PRODUCED, PipelineState.FAILED_PRODUCTION],
    PipelineState.PRODUCED:         [PipelineState.PENDING_APPROVAL],
    PipelineState.PENDING_APPROVAL: [PipelineState.APPROVED, PipelineState.REJECTED, PipelineState.DISCARDED],
    PipelineState.REJECTED:         [PipelineState.QUEUED, PipelineState.SCRIPTED, PipelineState.SEO_DONE, PipelineState.PRODUCED],
    PipelineState.FAILED_SCRIPT:    [PipelineState.QUEUED],
    PipelineState.FAILED_PRODUCTION:[PipelineState.SEO_DONE],
    PipelineState.FAILED_SEO:       [PipelineState.SCRIPTED],
}

FAILED_STATES = {
    PipelineState.FAILED_SCRIPT,
    PipelineState.FAILED_PRODUCTION,
    PipelineState.FAILED_SEO,
}

# Structured error taxonomy (Harnesses.md §3). transient/validation are
# retryable; model_refusal/tool_error case-by-case; fatal never retries.
ERROR_KINDS = frozenset(
    {"transient", "validation", "model_refusal", "tool_error", "fatal"}
)

# Maps the stage being verified to its videos column (Harnesses.md §4).
VERIFIED_AT_COLUMNS = {
    "script": "script_verified_at",
    "seo_thumbnail": "seo_verified_at",
    "production": "production_verified_at",
}


def mark_verified(conn: sqlite3.Connection, video_id: int, stage: str) -> None:
    """Stamp <stage>_verified_at = now for a video. Raises KeyError on unknown stage."""
    col = VERIFIED_AT_COLUMNS[stage]
    conn.execute(
        f"UPDATE videos SET {col} = ? WHERE id = ?",
        (datetime.utcnow().isoformat(), video_id),
    )
    conn.commit()


def is_fully_verified(conn: sqlite3.Connection, video_id: int) -> bool:
    """True only if every stage's verified_at is non-null."""
    row = conn.execute(
        "SELECT script_verified_at, seo_verified_at, production_verified_at "
        "FROM videos WHERE id = ?",
        (video_id,),
    ).fetchone()
    return bool(row) and all(row[c] for c in VERIFIED_AT_COLUMNS.values())


def create_video(conn: sqlite3.Connection, channel_id: str, topic_slug: str) -> int:
    """Insert a new video row in QUEUED state and return its integer id."""
    cursor = conn.execute(
        "INSERT INTO videos (channel_id, topic_slug) VALUES (?, ?)",
        (channel_id, topic_slug),
    )
    conn.commit()
    return cursor.lastrowid


def advance_state(
    conn: sqlite3.Connection,
    video_id: int,
    to_state: PipelineState,
    error: str | None = None,
    prompt_version: str | None = None,
    error_kind: str | None = None,
) -> None:
    """Transition a video to a new state, enforcing valid transitions.

    Raises ValueError if the video is not found or the transition is invalid.
    Increments retry_count when transitioning into a FAILED_* state.
    Logs every transition to the state_transitions audit table, recording the
    optional prompt_version so we can correlate quality regressions with
    specific prompt revisions.
    """
    row = conn.execute(
        "SELECT state, channel_id FROM videos WHERE id = ?", (video_id,)
    ).fetchone()
    if row is None:
        raise ValueError(f"Video {video_id} not found")

    from_state = PipelineState(row["state"])
    channel_id = row["channel_id"]

    allowed = TRANSITIONS.get(from_state, [])
    if to_state not in allowed:
        raise ValueError(
            f"Invalid transition {from_state} -> {to_state}. "
            f"Allowed: {[s.value for s in allowed]}"
        )

    now = datetime.utcnow().isoformat()

    conn.execute(
        "UPDATE videos SET state=?, updated_at=?, error=? WHERE id=?",
        (to_state.value, now, error, video_id),
    )

    if to_state in FAILED_STATES:
        conn.execute(
            "UPDATE videos SET retry_count = retry_count + 1 WHERE id=?",
            (video_id,),
        )

    conn.execute(
        "INSERT INTO state_transitions "
        "(video_id, channel_id, from_state, to_state, error, ts, prompt_version, error_kind) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        (
            video_id,
            channel_id,
            from_state.value,
            to_state.value,
            error,
            now,
            prompt_version,
            error_kind,
        ),
    )
    conn.commit()
