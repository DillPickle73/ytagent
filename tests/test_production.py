"""Unit tests for ProductionAgent: all Phase 4 requirements (AUDO-01 through VIDP-08).

All tests run in mock mode (YTAGENT_MOCK=1, no espeak-ng, no HF_TOKEN).
External libraries (kokoro, whisper, moviepy) are lazy-imported inside agent methods
and never imported directly here.
"""

import json
import shutil
from pathlib import Path

import pytest
from ytagent.agents.production import ProductionAgent
from ytagent.config.models import AppConfig
from ytagent.db.schema import init_db
from ytagent.db.state_machine import PipelineState, advance_state, create_video


# ---------------------------------------------------------------------------
# Shared fixtures
# ---------------------------------------------------------------------------


@pytest.fixture
def db():
    conn = init_db(":memory:")
    yield conn
    conn.close()


@pytest.fixture
def config():
    return AppConfig()


@pytest.fixture
def agent(db, config):
    return ProductionAgent(conn=db, config=config, channel_id="test")


@pytest.fixture
def script_on_disk(tmp_path):
    """Create a script JSON file in the expected location for produce()."""
    fixture = Path("ytagent/agents/fixtures/script_fixture.json")
    script_data = json.loads(fixture.read_text())
    script_dir = tmp_path / "test" / "scripts"
    script_dir.mkdir(parents=True)
    script_path = script_dir / f"{script_data['topic_slug']}.json"
    script_path.write_text(json.dumps(script_data))
    return tmp_path, script_data


# ---------------------------------------------------------------------------
# AUDO-01: TTS narration generation
# ---------------------------------------------------------------------------


def test_generate_audio_mock_returns_dict(agent, tmp_path):
    """AUDO-01: generate_audio returns dict with path/duration/sample_rate keys."""
    result = agent.generate_audio("Test narration text", tmp_path / "test.wav")
    assert isinstance(result, dict), "generate_audio must return a dict"
    assert "path" in result, "result must have 'path' key"
    assert "duration" in result, "result must have 'duration' key"
    assert "sample_rate" in result, "result must have 'sample_rate' key"
    assert (tmp_path / "test.wav").exists(), "WAV file must be created"
    assert (tmp_path / "test.wav").stat().st_size > 0, "WAV file must not be empty"


# ---------------------------------------------------------------------------
# AUDO-03: Audio output validation
# ---------------------------------------------------------------------------


def test_generate_audio_validates_output(agent, tmp_path):
    """AUDO-03: generate_audio returns valid duration and file size."""
    result = agent.generate_audio("This is a test sentence for duration checking.", tmp_path / "audo03.wav")
    assert "duration" in result, "result must have 'duration' key"
    assert isinstance(result["duration"], (int, float)), "'duration' must be numeric"
    assert result["duration"] > 0, "duration must be positive"
    out = tmp_path / "audo03.wav"
    assert out.exists(), "output file must exist"
    assert out.stat().st_size > 0, "output file must not be empty"


# ---------------------------------------------------------------------------
# AUDO-02: Whisper word-level caption timing
# ---------------------------------------------------------------------------


def test_generate_captions_mock_returns_word_timings(agent, tmp_path):
    """AUDO-02: generate_captions returns list of word timing dicts."""
    result = agent.generate_captions(tmp_path / "dummy.wav")
    assert isinstance(result, list), "generate_captions must return a list"
    assert len(result) > 0, "caption list must not be empty"
    for item in result:
        assert "word" in item, "each item must have 'word' key"
        assert "start" in item, "each item must have 'start' key"
        assert "end" in item, "each item must have 'end' key"
        assert item["start"] < item["end"], f"start ({item['start']}) must be < end ({item['end']})"


# ---------------------------------------------------------------------------
# VIDP-04: Visual template classification
# ---------------------------------------------------------------------------


def test_classify_template_data_viz(agent):
    """VIDP-04: data viz keywords map to 'data_viz' template."""
    assert agent._classify_template("chart showing growth", None) == "data_viz"
    assert agent._classify_template("graph comparing performance", None) == "data_viz"
    assert agent._classify_template("statistics bar chart", None) == "data_viz"
    assert agent._classify_template("data center numbers", None) == "data_viz"
    assert agent._classify_template("percentage growth rate", None) == "data_viz"


def test_classify_template_ken_burns(agent):
    """VIDP-04: aerial/landscape keywords map to 'ken_burns' template."""
    assert agent._classify_template("aerial establishing shot", None) == "ken_burns"
    assert agent._classify_template("wide landscape panorama", None) == "ken_burns"
    assert agent._classify_template("drone overhead footage", None) == "ken_burns"
    assert agent._classify_template("exterior building establishing", None) == "ken_burns"


def test_classify_template_gradient_text(agent):
    """VIDP-04: text/animation keywords map to 'gradient_text' template."""
    assert agent._classify_template("text animation overlay", None) == "gradient_text"
    assert agent._classify_template("title card words", None) == "gradient_text"
    assert agent._classify_template("animated overlay", None) == "gradient_text"


def test_classify_template_abstract_fallback(agent):
    """VIDP-04: unmatched B-roll falls back to 'abstract' template."""
    result = agent._classify_template("some random b-roll footage", None)
    assert result == "abstract", f"expected 'abstract', got {result!r}"


# ---------------------------------------------------------------------------
# VIDP-06: Template rotation enforcement
# ---------------------------------------------------------------------------


def test_classify_template_rotation_vidp06(agent):
    """VIDP-06: classify_template never returns the same type as last_template."""
    result = agent._classify_template("chart data viz", "data_viz")
    assert result != "data_viz", f"VIDP-06 rotation failed: returned {result!r} same as last"


def test_visual_log_tracks_template(agent, db):
    """VIDP-06: _log_template_type persists and _get_last_template_type retrieves."""
    # Initially no log entry
    assert agent._get_last_template_type("test") is None

    # Create real video records so FK constraint is satisfied
    from ytagent.db.state_machine import create_video
    vid1 = create_video(db, "test", "topic-log-1")
    vid2 = create_video(db, "test", "topic-log-2")

    # Log first template
    agent._log_template_type(vid1, "ken_burns")
    assert agent._get_last_template_type("test") == "ken_burns"

    # Log second template — should return the latest
    agent._log_template_type(vid2, "gradient_text")
    assert agent._get_last_template_type("test") == "gradient_text"


# ---------------------------------------------------------------------------
# VIDP-04: Pillow fallback visual generation
# ---------------------------------------------------------------------------


def test_generate_pillow_fallback_creates_image(agent, tmp_path):
    """VIDP-04/VIDG-05: Pillow fallback generates 720x1280 PNG for all 4 template types."""
    from PIL import Image

    for tt in ["gradient_text", "ken_burns", "data_viz", "abstract"]:
        out_path = tmp_path / f"{tt}.png"
        result = agent._generate_pillow_fallback("test text", out_path, tt)
        assert out_path.exists(), f"Pillow fallback must create file for {tt!r}"
        assert out_path.stat().st_size > 0, f"Pillow fallback file must not be empty for {tt!r}"
        img = Image.open(out_path)
        assert img.size == (720, 1280), (
            f"Pillow fallback for {tt!r} must be 720x1280 (VIDG-05), got {img.size}"
        )


# ---------------------------------------------------------------------------
# VIDP-05: FLUX.1 still generation (token check)
# ---------------------------------------------------------------------------


def test_flux_still_returns_none_without_token(agent, tmp_path, monkeypatch):
    """VIDP-05: _generate_flux_still returns None when HF_TOKEN is not set."""
    monkeypatch.delenv("HF_TOKEN", raising=False)
    result = agent._generate_flux_still("test prompt", tmp_path / "flux.png")
    assert result is None, "must return None when HF_TOKEN is absent"


# ---------------------------------------------------------------------------
# VIDP-04 + VIDP-05: make_scene_visual orchestration
# ---------------------------------------------------------------------------


def test_make_scene_visual_returns_dict(agent, db, tmp_path):
    """VIDP-04 + VIDP-05: make_scene_visual returns dict with required keys."""
    result = agent.make_scene_visual("aerial wide shot", 5.0, 0, 1, tmp_path)
    assert isinstance(result, dict), "make_scene_visual must return a dict"
    assert "image_path" in result, "result must have 'image_path' key"
    assert "template_type" in result, "result must have 'template_type' key"
    assert "duration" in result, "result must have 'duration' key"
    assert Path(result["image_path"]).exists(), "image_path must point to an existing file"
    assert result["duration"] == 5.0, "duration must match input"


# ---------------------------------------------------------------------------
# VIDP-01 + VIDP-08: produce() mock mode
# ---------------------------------------------------------------------------


def test_produce_mock_returns_fixture(agent, db, tmp_path, monkeypatch):
    """VIDP-01 + VIDP-08: produce() in mock mode returns fixture with mock=True."""
    import ytagent.agents.production as prod_module

    fixture = Path("ytagent/agents/fixtures/script_fixture.json")
    script_data = json.loads(fixture.read_text())
    topic_slug = script_data["topic_slug"]

    # Create video record in DB with channel_id="test"
    vid = create_video(db, "test", topic_slug)
    advance_state(db, vid, PipelineState.SCRIPTED)

    # Patch Path in the production module so "data/..." paths resolve under tmp_path
    original_path = prod_module.Path

    class PatchedPath(type(Path())):
        pass

    def patched_path_factory(*args, **kwargs):
        path_str = str(args[0]) if args else ""
        if path_str == "data":
            return tmp_path / "data"
        return original_path(*args, **kwargs)

    # Write script to where produce() will look: data/{channel_id}/scripts/{slug}.json
    script_dir = tmp_path / "data" / "test" / "scripts"
    script_dir.mkdir(parents=True)
    (script_dir / f"{topic_slug}.json").write_text(json.dumps(script_data))

    # Monkeypatch Path("data") -> tmp_path / "data"
    monkeypatch.setattr(prod_module, "Path", patched_path_factory)

    result = agent.produce(vid)
    assert result.get("mock") is True, f"produce() must return mock=True, got {result}"
    assert "video_path" in result, "produce() must include 'video_path' in result"
    assert "audio_path" in result, "produce() must include 'audio_path' in result"


# ---------------------------------------------------------------------------
# D-10: FLUX prompt generation
# ---------------------------------------------------------------------------


def test_build_flux_prompt(agent):
    """D-10: _build_flux_prompt wraps B-roll text in a cinematic prompt."""
    prompt = agent._build_flux_prompt("Data center exterior, wide shot")
    assert "Cinematic" in prompt, "prompt must include 'Cinematic'"
    assert "Data center exterior" in prompt, "prompt must include the original B-roll text"
    assert "9:16" in prompt, "prompt must specify 9:16 vertical format"


# ---------------------------------------------------------------------------
# D-01, D-03, D-07: Config defaults
# ---------------------------------------------------------------------------


def test_config_defaults(config):
    """D-01/D-03/D-07: ProductionConfig defaults match spec decisions."""
    assert config.production.voice == "am_michael", (
        f"D-01: voice must be 'am_michael', got {config.production.voice!r}"
    )
    assert config.production.speed == 1.1, (
        f"D-03: speed must be 1.1, got {config.production.speed}"
    )
    assert config.production.caption_y_position == 0.58, (
        f"D-07: caption_y_position must be 0.58, got {config.production.caption_y_position}"
    )
    assert config.production.sfx_path == "ytagent/assets/intro_sfx.wav", (
        f"D-15: sfx_path must be 'ytagent/assets/intro_sfx.wav', got {config.production.sfx_path!r}"
    )


# ---------------------------------------------------------------------------
# Integration: orchestrator wiring (added in Task 2)
# ---------------------------------------------------------------------------


def test_orchestrator_production_wiring(db, config, script_on_disk, monkeypatch):
    """Integration: orchestrator dispatches ProductionAgent at SCRIPTED->PRODUCED."""
    from ytagent.agents.script import ScriptAgent
    from ytagent.orchestrator import Orchestrator

    tmp_path, script_data = script_on_disk
    vid = create_video(db, "test", script_data["topic_slug"])
    advance_state(db, vid, PipelineState.SCRIPTED)

    # Monkeypatch ProductionAgent.produce to avoid full pipeline
    produced = {"called": False}

    def mock_produce(self, video_id):
        produced["called"] = True
        return {
            "mock": True,
            "video_path": "test.mp4",
            "video_duration": 55.0,
            "audio_path": "test.wav",
            "audio_duration": 55.0,
            "caption_count": 50,
            "template_type": "gradient_text",
        }

    monkeypatch.setattr(ProductionAgent, "produce", mock_produce)
    # Stub script agent so it doesn't try to run (video already SCRIPTED)
    monkeypatch.setattr(ScriptAgent, "generate", lambda self, video_id=None: {})

    orch = Orchestrator(conn=db, config=config)
    final = orch.process_video(vid)

    assert produced["called"], "ProductionAgent.produce was not called by orchestrator"
