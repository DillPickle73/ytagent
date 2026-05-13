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


def test_orchestrator_skips_redundant_success_advance(conn, monkeypatch):
    """Regression: SeoThumbnailAgent advances to SEO_DONE internally; the
    orchestrator must NOT then try SEO_DONE -> SEO_DONE (invalid transition)."""
    from ytagent.db.state_machine import advance_state

    monkeypatch.setattr(ScriptAgent, "generate", lambda self, video_id=None: VALID_SCRIPT)

    def seo_that_advances(self, video_id):
        advance_state(self.conn, video_id, PipelineState.SEO_DONE)
        return {"mock": True}

    monkeypatch.setattr(SeoThumbnailAgent, "generate_metadata", seo_that_advances)
    monkeypatch.setattr(ProductionAgent, "produce", lambda self, video_id: _MOCK_PRODUCE_RESULT)

    config = AppConfig()
    orchestrator = Orchestrator(conn, config)
    vid = create_video(conn, "test-channel", "topic-idempotent")
    final = orchestrator.process_video(vid)

    assert final == PipelineState.PENDING_APPROVAL


def test_pipeline_stages_run_seo_before_production():
    """VRAM-01: all LLM agents must run before production."""
    from ytagent.orchestrator import PIPELINE_STAGES
    stage_order = [agent for _, _, agent in PIPELINE_STAGES if agent]
    script_idx = stage_order.index("script")
    seo_idx = stage_order.index("seo_thumbnail")
    prod_idx = stage_order.index("production")
    assert script_idx < seo_idx < prod_idx, (
        f"Expected script < seo_thumbnail < production; got {stage_order}"
    )


def test_orchestrator_records_prompt_version_on_success(
    conn, orchestrator, monkeypatch
):
    """Each success transition records the agent's prompt_version. Production
    has no LLM so its column stays NULL; the auto-advance into PENDING_APPROVAL
    is also NULL."""
    monkeypatch.setattr(
        ScriptAgent, "generate", lambda self, video_id=None: VALID_SCRIPT
    )
    monkeypatch.setattr(
        ProductionAgent, "produce", lambda self, video_id: _MOCK_PRODUCE_RESULT
    )
    monkeypatch.setattr(
        SeoThumbnailAgent, "generate_metadata",
        lambda self, video_id: {"mock": True},
    )

    vid = create_video(conn, "test", "pv-success")
    orchestrator.process_video(vid)

    by_to_state = {
        r["to_state"]: r["prompt_version"]
        for r in conn.execute(
            "SELECT to_state, prompt_version FROM state_transitions "
            "WHERE video_id=? ORDER BY id",
            (vid,),
        ).fetchall()
    }
    assert by_to_state["SCRIPTED"] == "v1"
    assert by_to_state["SEO_DONE"] == "v1"
    assert by_to_state["PRODUCED"] is None       # ProductionAgent has no LLM
    assert by_to_state["PENDING_APPROVAL"] is None  # auto-advance, no agent


def test_orchestrator_records_prompt_version_on_failure(
    conn, orchestrator, monkeypatch
):
    """When a stage raises, the FAILED_* transition records prompt_version too."""
    def boom(self, video_id=None):
        raise RuntimeError("script blew up")
    monkeypatch.setattr(ScriptAgent, "generate", boom)

    vid = create_video(conn, "test", "pv-failure")
    orchestrator.process_video(vid)

    row = conn.execute(
        "SELECT prompt_version, error FROM state_transitions "
        "WHERE video_id=? AND to_state='FAILED_SCRIPT'",
        (vid,),
    ).fetchone()
    assert row is not None, "expected a FAILED_SCRIPT transition row"
    assert row["prompt_version"] == "v1"
    assert "script blew up" in (row["error"] or "")


def test_stage_fail_map_covers_new_order():
    """Every non-terminal stage must map to a FAILED_* target."""
    from ytagent.orchestrator import PIPELINE_STAGES, STAGE_FAIL_MAP
    from ytagent.db.state_machine import PipelineState
    for from_state, _, agent in PIPELINE_STAGES:
        if agent is None:
            continue  # auto-advance stages do not need a fail target
        assert from_state in STAGE_FAIL_MAP, (
            f"{from_state} has agent '{agent}' but no STAGE_FAIL_MAP entry"
        )
