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

# Schema-valid SEO metadata (>=10 tags, exactly 3 hashtags incl #Shorts) so the
# orchestrator validation gate (Weeks 3-4) passes on the happy path.
VALID_SEO_META = {
    "title_a": "The Shocking Truth About AI",
    "title_b": "How One Model Changed Everything",
    "description": "A deep dive into the story. Follow for more. #Shorts",
    "tags": [f"tag{i}" for i in range(15)],
    "hashtags": ["#Shorts", "#AI", "#Tech"],
    "thumbnail_prompt": "dark cinematic server room",
    "thumbnail_text": "AI TRUTH",
}


def _slug_for(agent, video_id):
    return agent.conn.execute(
        "SELECT topic_slug FROM videos WHERE id=?", (video_id,)
    ).fetchone()["topic_slug"]


# Agent mocks that write the artifact the validation gate reads. They model what
# the real agents do (emit a file under data/{channel}/...). Tests using them
# must monkeypatch.chdir(tmp_path) so the relative data/ paths land in tmp.
def _mock_script_generate(self, video_id=None):
    slug = _slug_for(self, video_id)
    p = Path(f"data/{self.channel_id}/scripts/{slug}.json")
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(VALID_SCRIPT))
    return VALID_SCRIPT


def _mock_seo_generate(self, video_id):
    slug = _slug_for(self, video_id)
    p = Path(f"data/{self.channel_id}/metadata/{slug}.json")
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(VALID_SEO_META))
    return VALID_SEO_META


def _mock_production_produce(self, video_id):
    slug = _slug_for(self, video_id)
    p = Path(f"data/{self.channel_id}/renders/{slug}.mp4")
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(b"\x00" * 2048)
    return _MOCK_PRODUCE_RESULT


@pytest.fixture
def orchestrator(conn):
    config = AppConfig()
    return Orchestrator(conn, config)


def test_orchestrator_full_pipeline(conn, orchestrator, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(ScriptAgent, "generate", _mock_script_generate)
    monkeypatch.setattr(ProductionAgent, "produce", _mock_production_produce)
    monkeypatch.setattr(SeoThumbnailAgent, "generate_metadata", _mock_seo_generate)
    vid = create_video(conn, "test", "topic-1")
    final = orchestrator.process_video(vid)
    assert final == PipelineState.PENDING_APPROVAL


def test_orchestrator_pauses_at_pending(conn, orchestrator, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(ScriptAgent, "generate", _mock_script_generate)
    monkeypatch.setattr(ProductionAgent, "produce", _mock_production_produce)
    monkeypatch.setattr(SeoThumbnailAgent, "generate_metadata", _mock_seo_generate)
    vid = create_video(conn, "test", "topic-2")
    orchestrator.process_video(vid)
    row = conn.execute("SELECT state FROM videos WHERE id=?", (vid,)).fetchone()
    assert row["state"] == "PENDING_APPROVAL"
    # Verify it has NOT been auto-approved
    assert row["state"] != "APPROVED"


def test_orchestrator_run_creates_video(conn, orchestrator, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(ScriptAgent, "generate", _mock_script_generate)
    monkeypatch.setattr(ProductionAgent, "produce", _mock_production_produce)
    monkeypatch.setattr(SeoThumbnailAgent, "generate_metadata", _mock_seo_generate)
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
    """Orchestrator calls the real ScriptAgent.generate at QUEUED->SCRIPTED.

    Runs under a tmp cwd so the real mock-mode ScriptAgent reads the topic queue
    and writes its script artifact where the validation gate then reads it.
    """
    monkeypatch.chdir(tmp_path)
    channel_dir = tmp_path / "data" / "test-channel"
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

    # SEO + production are stubbed with artifact-writing mocks so the gate passes.
    monkeypatch.setattr(ProductionAgent, "produce", _mock_production_produce)
    monkeypatch.setattr(SeoThumbnailAgent, "generate_metadata", _mock_seo_generate)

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


def test_orchestrator_skips_redundant_success_advance(conn, tmp_path, monkeypatch):
    """Regression: SeoThumbnailAgent advances to SEO_DONE internally; the
    orchestrator must NOT then try SEO_DONE -> SEO_DONE (invalid transition)."""
    from ytagent.db.state_machine import advance_state

    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(ScriptAgent, "generate", _mock_script_generate)

    def seo_that_advances(self, video_id):
        # Write the metadata artifact (so the gate passes) AND advance internally,
        # reproducing the real SeoThumbnailAgent behaviour the regression guards.
        _mock_seo_generate(self, video_id)
        advance_state(self.conn, video_id, PipelineState.SEO_DONE)
        return VALID_SEO_META

    monkeypatch.setattr(SeoThumbnailAgent, "generate_metadata", seo_that_advances)
    monkeypatch.setattr(ProductionAgent, "produce", _mock_production_produce)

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
    conn, orchestrator, tmp_path, monkeypatch
):
    """Each success transition records the agent's prompt_version. Production
    has no LLM so its column stays NULL; the auto-advance into PENDING_APPROVAL
    is also NULL."""
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(ScriptAgent, "generate", _mock_script_generate)
    monkeypatch.setattr(ProductionAgent, "produce", _mock_production_produce)
    monkeypatch.setattr(SeoThumbnailAgent, "generate_metadata", _mock_seo_generate)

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


def test_stage_marks_verified_on_success(conn, orchestrator, tmp_path, monkeypatch):
    """Weeks 3-4: a clean run stamps all three per-stage verified_at columns."""
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(ScriptAgent, "generate", _mock_script_generate)
    monkeypatch.setattr(ProductionAgent, "produce", _mock_production_produce)
    monkeypatch.setattr(SeoThumbnailAgent, "generate_metadata", _mock_seo_generate)

    vid = create_video(conn, "test", "verify-topic")
    orchestrator.process_video(vid)

    row = conn.execute(
        "SELECT script_verified_at, seo_verified_at, production_verified_at "
        "FROM videos WHERE id=?",
        (vid,),
    ).fetchone()
    assert row["script_verified_at"] is not None
    assert row["seo_verified_at"] is not None
    assert row["production_verified_at"] is not None


def test_invalid_script_artifact_routes_to_failed_validation(conn, orchestrator, tmp_path, monkeypatch):
    """Weeks 3-4: a structurally-invalid script artifact fails the gate and the
    FAILED_SCRIPT transition is tagged error_kind='validation'."""
    monkeypatch.chdir(tmp_path)

    def write_bad_script(self, video_id=None):
        slug = _slug_for(self, video_id)
        p = Path(f"data/{self.channel_id}/scripts/{slug}.json")
        p.parent.mkdir(parents=True, exist_ok=True)
        # Missing required 'lines' (and others) -> ScriptModel validation fails.
        p.write_text(json.dumps({"topic_slug": slug, "lines": []}))
        return {"bad": True}

    monkeypatch.setattr(ScriptAgent, "generate", write_bad_script)

    vid = create_video(conn, "test", "bad-script-topic")
    final = orchestrator.process_video(vid)

    assert final == PipelineState.FAILED_SCRIPT
    row = conn.execute(
        "SELECT error_kind FROM state_transitions "
        "WHERE video_id=? AND to_state='FAILED_SCRIPT' ORDER BY id DESC LIMIT 1",
        (vid,),
    ).fetchone()
    assert row["error_kind"] == "validation"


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
