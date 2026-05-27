"""Tests for ytagent/db/state_machine.py — pipeline state transitions."""
import pytest
from ytagent.db.state_machine import PipelineState, advance_state, create_video


def test_valid_full_chain(conn):
    vid = create_video(conn, "test", "slug-1")
    for state in [
        PipelineState.SCRIPTED,
        PipelineState.SEO_DONE,
        PipelineState.PRODUCED,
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
        PipelineState.SEO_DONE,
        PipelineState.PRODUCED,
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


def test_scripted_advances_to_seo_done(conn):
    """New order: SCRIPTED → SEO_DONE (was SCRIPTED → PRODUCED)."""
    vid = create_video(conn, "test", "phase9-1")
    advance_state(conn, vid, PipelineState.SCRIPTED)
    advance_state(conn, vid, PipelineState.SEO_DONE)
    row = conn.execute("SELECT state FROM videos WHERE id=?", (vid,)).fetchone()
    assert row["state"] == "SEO_DONE"


def test_seo_done_advances_to_produced(conn):
    """New order: SEO_DONE → PRODUCED (was PRODUCED → SEO_DONE)."""
    vid = create_video(conn, "test", "phase9-2")
    advance_state(conn, vid, PipelineState.SCRIPTED)
    advance_state(conn, vid, PipelineState.SEO_DONE)
    advance_state(conn, vid, PipelineState.PRODUCED)
    row = conn.execute("SELECT state FROM videos WHERE id=?", (vid,)).fetchone()
    assert row["state"] == "PRODUCED"


def test_produced_advances_to_pending_approval(conn):
    """New order: PRODUCED → PENDING_APPROVAL (was SEO_DONE → PENDING_APPROVAL)."""
    vid = create_video(conn, "test", "phase9-3")
    for s in [PipelineState.SCRIPTED, PipelineState.SEO_DONE, PipelineState.PRODUCED]:
        advance_state(conn, vid, s)
    advance_state(conn, vid, PipelineState.PENDING_APPROVAL)
    row = conn.execute("SELECT state FROM videos WHERE id=?", (vid,)).fetchone()
    assert row["state"] == "PENDING_APPROVAL"


def test_scripted_to_produced_is_rejected(conn):
    """Legacy adjacency: SCRIPTED → PRODUCED must now be invalid."""
    vid = create_video(conn, "test", "phase9-4")
    advance_state(conn, vid, PipelineState.SCRIPTED)
    with pytest.raises(ValueError, match="Invalid transition"):
        advance_state(conn, vid, PipelineState.PRODUCED)


def test_failed_production_retries_from_seo_done(conn):
    """Retry edge: FAILED_PRODUCTION → SEO_DONE (was → SCRIPTED)."""
    vid = create_video(conn, "test", "phase9-5")
    for s in [PipelineState.SCRIPTED, PipelineState.SEO_DONE]:
        advance_state(conn, vid, s)
    advance_state(conn, vid, PipelineState.FAILED_PRODUCTION)
    advance_state(conn, vid, PipelineState.SEO_DONE)
    row = conn.execute("SELECT state FROM videos WHERE id=?", (vid,)).fetchone()
    assert row["state"] == "SEO_DONE"


def test_failed_seo_retries_from_scripted(conn):
    """Retry edge: FAILED_SEO → SCRIPTED (was → PRODUCED)."""
    vid = create_video(conn, "test", "phase9-6")
    advance_state(conn, vid, PipelineState.SCRIPTED)
    advance_state(conn, vid, PipelineState.FAILED_SEO)
    advance_state(conn, vid, PipelineState.SCRIPTED)
    row = conn.execute("SELECT state FROM videos WHERE id=?", (vid,)).fetchone()
    assert row["state"] == "SCRIPTED"


def test_advance_state_writes_prompt_version(conn):
    vid = create_video(conn, "test", "pv-1")
    advance_state(conn, vid, PipelineState.SCRIPTED, prompt_version="v1")
    row = conn.execute(
        "SELECT prompt_version FROM state_transitions WHERE video_id=?",
        (vid,),
    ).fetchone()
    assert row["prompt_version"] == "v1"


def test_advance_state_default_prompt_version_is_null(conn):
    """Backward compat: existing call sites that don't pass prompt_version
    must still work and store NULL."""
    vid = create_video(conn, "test", "pv-2")
    advance_state(conn, vid, PipelineState.SCRIPTED)  # no kwarg
    row = conn.execute(
        "SELECT prompt_version FROM state_transitions WHERE video_id=?",
        (vid,),
    ).fetchone()
    assert row["prompt_version"] is None


def test_advance_state_prompt_version_on_failure_path(conn):
    """prompt_version threads through FAILED_* transitions too — needed
    because diagnostic value is highest when a stage fails."""
    vid = create_video(conn, "test", "pv-3")
    advance_state(conn, vid, PipelineState.FAILED_SCRIPT,
                  error="boom", prompt_version="v2")
    row = conn.execute(
        "SELECT prompt_version, error FROM state_transitions WHERE video_id=?",
        (vid,),
    ).fetchone()
    assert row["prompt_version"] == "v2"
    assert row["error"] == "boom"


def test_mark_verified_and_full_verification(conn):
    from ytagent.db.state_machine import mark_verified, is_fully_verified, create_video
    vid = create_video(conn, "c", "slug")
    assert not is_fully_verified(conn, vid)
    for stage in ("script", "seo_thumbnail", "production"):
        mark_verified(conn, vid, stage)
    assert is_fully_verified(conn, vid)


def test_advance_state_records_error_kind(conn):
    from ytagent.db.state_machine import advance_state, create_video, PipelineState
    vid = create_video(conn, "c", "slug")
    advance_state(conn, vid, PipelineState.FAILED_SCRIPT, error="boom", error_kind="validation")
    row = conn.execute(
        "SELECT error_kind FROM state_transitions WHERE video_id=? ORDER BY id DESC LIMIT 1",
        (vid,),
    ).fetchone()
    assert row["error_kind"] == "validation"
