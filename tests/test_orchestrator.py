import pytest
from ytagent.orchestrator import Orchestrator
from ytagent.db.state_machine import PipelineState, create_video
from ytagent.config.models import AppConfig


@pytest.fixture
def orchestrator(conn):
    config = AppConfig()
    return Orchestrator(conn, config)


def test_orchestrator_full_pipeline(conn, orchestrator):
    vid = create_video(conn, "test", "topic-1")
    final = orchestrator.process_video(vid)
    assert final == PipelineState.PENDING_APPROVAL


def test_orchestrator_pauses_at_pending(conn, orchestrator):
    vid = create_video(conn, "test", "topic-2")
    orchestrator.process_video(vid)
    row = conn.execute("SELECT state FROM videos WHERE id=?", (vid,)).fetchone()
    assert row["state"] == "PENDING_APPROVAL"
    # Verify it has NOT been auto-approved
    assert row["state"] != "APPROVED"


def test_orchestrator_run_creates_video(conn, orchestrator):
    result = orchestrator.run(topic_slug="new-topic", channel_id="test")
    assert result == PipelineState.PENDING_APPROVAL
    row = conn.execute(
        "SELECT topic_slug FROM videos WHERE channel_id='test'"
    ).fetchone()
    assert row["topic_slug"] == "new-topic"


def test_orchestrator_no_queued(conn, orchestrator):
    result = orchestrator.run(channel_id="empty-channel")
    assert result is None
