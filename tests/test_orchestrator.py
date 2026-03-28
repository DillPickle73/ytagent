import json
import shutil
from pathlib import Path

import pytest
from ytagent.orchestrator import Orchestrator
from ytagent.agents.production import ProductionAgent
from ytagent.agents.script import ScriptAgent
from ytagent.agents.seo_thumbnail import SeoThumbnailAgent
from ytagent.db.state_machine import PipelineState, create_video
from ytagent.config.models import AppConfig

# Stub produce() so orchestrator tests don't require script files on disk
_MOCK_PRODUCE_RESULT = {
    "mock": True,
    "video_path": "test.mp4",
    "video_duration": 55.0,
    "audio_path": "test.wav",
    "audio_duration": 55.0,
    "caption_count": 50,
    "template_type": "gradient_text",
}

VALID_SCRIPT = {
    "topic_slug": "test-topic",
    "topic_title": "Test Topic",
    "trend_score": 0.75,
    "source": "pytrends",
    "hook_style": "shocking_stat",
    "narrative_arc": "mystery_reveal",
    "word_count": 20,
    "cta_text": "Follow for more",
    "lines": [
        {"narration": "This shocking secret will change everything.", "b_roll": "wide shot", "section": "hook"},
        {"narration": "But the truth is hidden.", "b_roll": "close up", "section": "setup"},
        {"narration": "Follow for more.", "b_roll": "logo", "section": "cta"},
    ],
}


@pytest.fixture
def orchestrator(conn):
    config = AppConfig()
    return Orchestrator(conn, config)


def test_orchestrator_full_pipeline(conn, orchestrator, monkeypatch):
    monkeypatch.setattr(ScriptAgent, "generate", lambda self, video_id=None: VALID_SCRIPT)
    monkeypatch.setattr(ProductionAgent, "produce", lambda self, video_id: _MOCK_PRODUCE_RESULT)
    monkeypatch.setattr(SeoThumbnailAgent, "generate_metadata", lambda self, video_id: {"mock": True})
    vid = create_video(conn, "test", "topic-1")
    final = orchestrator.process_video(vid)
    assert final == PipelineState.PENDING_APPROVAL


def test_orchestrator_pauses_at_pending(conn, orchestrator, monkeypatch):
    monkeypatch.setattr(ScriptAgent, "generate", lambda self, video_id=None: VALID_SCRIPT)
    monkeypatch.setattr(ProductionAgent, "produce", lambda self, video_id: _MOCK_PRODUCE_RESULT)
    monkeypatch.setattr(SeoThumbnailAgent, "generate_metadata", lambda self, video_id: {"mock": True})
    vid = create_video(conn, "test", "topic-2")
    orchestrator.process_video(vid)
    row = conn.execute("SELECT state FROM videos WHERE id=?", (vid,)).fetchone()
    assert row["state"] == "PENDING_APPROVAL"
    # Verify it has NOT been auto-approved
    assert row["state"] != "APPROVED"


def test_orchestrator_run_creates_video(conn, orchestrator, monkeypatch):
    monkeypatch.setattr(ScriptAgent, "generate", lambda self, video_id=None: VALID_SCRIPT)
    monkeypatch.setattr(ProductionAgent, "produce", lambda self, video_id: _MOCK_PRODUCE_RESULT)
    monkeypatch.setattr(SeoThumbnailAgent, "generate_metadata", lambda self, video_id: {"mock": True})
    result = orchestrator.run(topic_slug="new-topic", channel_id="test")
    assert result == PipelineState.PENDING_APPROVAL
    row = conn.execute(
        "SELECT topic_slug FROM videos WHERE channel_id='test'"
    ).fetchone()
    assert row["topic_slug"] == "new-topic"


def test_orchestrator_no_queued(conn, orchestrator):
    result = orchestrator.run(channel_id="empty-channel")
    assert result is None


def test_script_agent_called_at_queued(conn, tmp_path, monkeypatch):
    """Orchestrator calls ScriptAgent.generate at QUEUED->SCRIPTED."""
    # Set up topic_queue.json in tmp_path so ScriptAgent mock mode can read it
    channel_dir = tmp_path / "test-channel"
    channel_dir.mkdir(parents=True)
    queue = {
        "topics": [
            {
                "title": "The Hidden Cost of AI Training",
                "slug": "hidden-cost-of-ai-training",
                "score": 0.87,
                "source": "pytrends",
                "score_breakdown": {},
            }
        ]
    }
    (channel_dir / "topic_queue.json").write_text(json.dumps(queue))

    # Monkeypatch Path so ScriptAgent reads from tmp_path
    original_path = Path

    def patched_path(*args):
        path_str = str(args[0]) if args else ""
        if path_str.startswith("data/"):
            return tmp_path / path_str[len("data/"):]
        return original_path(*args)

    monkeypatch.setattr("ytagent.agents.script.Path", patched_path)
    # Stub ProductionAgent.produce to avoid script file lookup
    monkeypatch.setattr(ProductionAgent, "produce", lambda self, video_id: _MOCK_PRODUCE_RESULT)
    monkeypatch.setattr(SeoThumbnailAgent, "generate_metadata", lambda self, video_id: {"mock": True})

    config = AppConfig()
    orchestrator = Orchestrator(conn, config)
    vid = create_video(conn, "test-channel", "test-topic")
    final = orchestrator.process_video(vid)

    assert final == PipelineState.SCRIPTED or final == PipelineState.PENDING_APPROVAL
    # Verify state advanced past QUEUED to at least SCRIPTED
    row = conn.execute("SELECT state FROM videos WHERE id=?", (vid,)).fetchone()
    assert row["state"] in ("SCRIPTED", "PRODUCED", "SEO_DONE", "PENDING_APPROVAL")


def test_script_agent_failure_marks_failed(conn, monkeypatch):
    """Orchestrator advances to FAILED_SCRIPT when ScriptAgent.generate raises."""
    monkeypatch.setattr(
        ScriptAgent,
        "generate",
        lambda self, video_id=None: (_ for _ in ()).throw(
            RuntimeError("Script rejected 3 times: definition_hook")
        ),
    )
    config = AppConfig()
    orchestrator = Orchestrator(conn, config)
    vid = create_video(conn, "test-channel", "fail-topic")
    final = orchestrator.process_video(vid)
    assert final == PipelineState.FAILED_SCRIPT
