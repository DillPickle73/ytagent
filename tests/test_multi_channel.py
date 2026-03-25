import pytest
from ytagent.db.state_machine import PipelineState, advance_state, create_video
from ytagent.tools.filesystem import ensure_channel_dirs
from pathlib import Path


def test_multi_channel_isolation(conn):
    """Videos on different channels don't interfere with each other."""
    vid_a = create_video(conn, "channel-a", "topic-a")
    vid_b = create_video(conn, "channel-b", "topic-b")

    advance_state(conn, vid_a, PipelineState.SCRIPTED)

    # Channel A's video is SCRIPTED
    row_a = conn.execute(
        "SELECT state FROM videos WHERE id=?", (vid_a,)
    ).fetchone()
    assert row_a["state"] == "SCRIPTED"

    # Channel B's video is still QUEUED — not affected
    row_b = conn.execute(
        "SELECT state FROM videos WHERE id=?", (vid_b,)
    ).fetchone()
    assert row_b["state"] == "QUEUED"

    # Channel-scoped queries return only that channel's videos
    a_videos = conn.execute(
        "SELECT * FROM videos WHERE channel_id='channel-a'"
    ).fetchall()
    b_videos = conn.execute(
        "SELECT * FROM videos WHERE channel_id='channel-b'"
    ).fetchall()
    assert len(a_videos) == 1
    assert len(b_videos) == 1


def test_multi_channel_dirs(tmp_path):
    """Two channels get separate, non-overlapping directory trees."""
    dirs_a = ensure_channel_dirs("channel-a", base=str(tmp_path))
    dirs_b = ensure_channel_dirs("channel-b", base=str(tmp_path))

    assert (tmp_path / "channel-a" / "scripts").is_dir()
    assert (tmp_path / "channel-b" / "scripts").is_dir()
    assert dirs_a["scripts"] != dirs_b["scripts"]


def test_default_channel_single_mode(conn):
    """Single channel 'default' works without special config (INFRA-16)."""
    vid = create_video(conn, "default", "topic-default")
    advance_state(conn, vid, PipelineState.SCRIPTED)
    row = conn.execute(
        "SELECT * FROM videos WHERE channel_id='default' AND state='SCRIPTED'"
    ).fetchone()
    assert row is not None
