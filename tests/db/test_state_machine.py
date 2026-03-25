"""Tests for ytagent/db/state_machine.py — pipeline state transitions."""
import pytest
from ytagent.db.state_machine import PipelineState, advance_state, create_video


def test_valid_full_chain(conn):
    vid = create_video(conn, "test", "slug-1")
    for state in [
        PipelineState.SCRIPTED,
        PipelineState.PRODUCED,
        PipelineState.THUMBNAILED,
        PipelineState.SEO_DONE,
        PipelineState.PENDING_APPROVAL,
    ]:
        advance_state(conn, vid, state)
    row = conn.execute("SELECT state FROM videos WHERE id=?", (vid,)).fetchone()
    assert row["state"] == "PENDING_APPROVAL"


def test_invalid_transition_raises(conn):
    vid = create_video(conn, "test", "slug-2")
    with pytest.raises(ValueError, match="Invalid transition"):
        advance_state(conn, vid, PipelineState.APPROVED)


def test_failed_state_increments_retry(conn):
    vid = create_video(conn, "test", "slug-3")
    advance_state(conn, vid, PipelineState.FAILED_SCRIPT)
    row = conn.execute("SELECT retry_count FROM videos WHERE id=?", (vid,)).fetchone()
    assert row["retry_count"] == 1


def test_state_transitions_logged(conn):
    vid = create_video(conn, "test", "slug-4")
    advance_state(conn, vid, PipelineState.SCRIPTED)
    rows = conn.execute(
        "SELECT * FROM state_transitions WHERE video_id=?", (vid,)
    ).fetchall()
    assert len(rows) == 1
    assert rows[0]["from_state"] == "QUEUED"
    assert rows[0]["to_state"] == "SCRIPTED"


def test_rejected_requeues(conn):
    vid = create_video(conn, "test", "slug-5")
    for s in [
        PipelineState.SCRIPTED,
        PipelineState.PRODUCED,
        PipelineState.THUMBNAILED,
        PipelineState.SEO_DONE,
        PipelineState.PENDING_APPROVAL,
        PipelineState.REJECTED,
    ]:
        advance_state(conn, vid, s)
    advance_state(conn, vid, PipelineState.QUEUED)
    row = conn.execute("SELECT state FROM videos WHERE id=?", (vid,)).fetchone()
    assert row["state"] == "QUEUED"


def test_create_video_returns_id(conn):
    vid = create_video(conn, "test", "slug-6")
    assert isinstance(vid, int)
    assert vid > 0
