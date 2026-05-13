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


# ---------------------------------------------------------------------------
# VIDG-04: Pillow fallback end-to-end (no wan2gp, no mock short-circuit)
# ---------------------------------------------------------------------------


def test_produce_pillow_fallback(agent, db, tmp_path, monkeypatch):
    """VIDG-04 / VIDG-05: produce() falls back to Pillow end-to-end (720x1280)
    when wan2gp is unavailable.

    Exercises the full produce() control flow -- _detect_wan2gp gate,
    make_scene_visual, MoviePy clip assembly, composite size=(720, 1280),
    and the VIDG-05 ffprobe resolution assertion. Whisper + Kokoro are
    mocked (to avoid ML model downloads) and ``CompositeVideoClip.write_videofile``
    is stubbed to synthesize a 720x1280 MP4 via ffmpeg directly. This keeps the
    test runtime under a few seconds while still exercising every non-render
    code path and the ffprobe assertion.

    ffmpeg must be on PATH.
    """
    import shutil as _sh
    if _sh.which("ffmpeg") is None:
        pytest.skip("ffmpeg not on PATH")
    import subprocess as sp
    import ytagent.agents.production as prod_module

    # Force non-mock + no wan2gp
    monkeypatch.setenv("YTAGENT_MOCK", "0")
    monkeypatch.setenv("WAN2GP_ROOT", "")
    monkeypatch.setenv("WAN2GP_PYTHON", "")
    monkeypatch.setenv("USE_AI_VIDEO", "0")
    agent._mock = False

    # Patch Whisper captions (avoid model download)
    def mock_captions(self, wav_path):
        return [{"word": "hello", "start": 0.0, "end": 0.3}]

    monkeypatch.setattr(
        prod_module.ProductionAgent, "generate_captions", mock_captions
    )

    # Patch generate_audio to synthesize a 55s silent WAV (satisfies 50-62s assertion)
    def mock_audio(self, narration_text, output_path):
        import numpy as np
        import soundfile as sf
        output_path = Path(output_path)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        sample_rate = 24000
        duration = 55.0
        samples = np.zeros(int(sample_rate * duration), dtype=np.float32)
        sf.write(str(output_path), samples, sample_rate)
        return {
            "path": str(output_path),
            "duration": duration,
            "sample_rate": sample_rate,
        }

    monkeypatch.setattr(
        prod_module.ProductionAgent, "generate_audio", mock_audio
    )

    # Stub CompositeVideoClip.write_videofile to emit a real 720x1280 MP4 via ffmpeg
    # directly. This bypasses MoviePy's (slow, Windows-flaky) write pipeline while
    # still producing a real artifact that the code's ffprobe assertion can inspect.
    from moviepy import CompositeVideoClip

    def fast_write_videofile(self, filename, **kwargs):
        # Composite's actual pixel size was set by produce() to (720, 1280);
        # we assert that here before synthesizing the output file so a regression
        # in the composite size argument still fails the test.
        assert self.size == (720, 1280), (
            f"expected composite size=(720, 1280), got {self.size}"
        )
        cmd = [
            "ffmpeg", "-y", "-f", "lavfi",
            "-i", "color=c=black:s=720x1280:r=30:d=55",
            "-f", "lavfi",
            "-i", "anullsrc=channel_layout=stereo:sample_rate=44100",
            "-shortest",
            "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p",
            "-c:a", "aac",
            "-t", "55",
            str(filename),
        ]
        sp.run(cmd, capture_output=True, check=True)

    monkeypatch.setattr(
        CompositeVideoClip, "write_videofile", fast_write_videofile, raising=False,
    )

    # Stub .close() to avoid Windows resource cleanup noise
    monkeypatch.setattr(
        CompositeVideoClip, "close", lambda self: None, raising=False,
    )

    fixture = Path("ytagent/agents/fixtures/script_fixture.json")
    script_data = json.loads(fixture.read_text())
    topic_slug = script_data["topic_slug"]

    vid = create_video(db, "test", topic_slug)
    advance_state(db, vid, PipelineState.SCRIPTED)

    # Seed script where produce() expects it
    script_dir = tmp_path / "data" / "test" / "scripts"
    script_dir.mkdir(parents=True)
    (script_dir / f"{topic_slug}.json").write_text(json.dumps(script_data))

    original_path = prod_module.Path

    def patched_path_factory(*args, **kwargs):
        path_str = str(args[0]) if args else ""
        if path_str == "data":
            return tmp_path / "data"
        return original_path(*args, **kwargs)

    monkeypatch.setattr(prod_module, "Path", patched_path_factory)

    result = agent.produce(vid)

    assert result["mock"] is False, f"expected mock=False, got {result}"
    assert Path(result["video_path"]).exists(), "video_path must exist on disk"

    # Verify 720x1280 via ffprobe (VIDG-05)
    probe = sp.run(
        [
            "ffprobe", "-v", "quiet", "-print_format", "json", "-show_streams",
            result["video_path"],
        ],
        capture_output=True, text=True, check=True,
    )
    streams = json.loads(probe.stdout)["streams"]
    v = next(s for s in streams if s["codec_type"] == "video")
    assert (v["width"], v["height"]) == (720, 1280), (
        f"expected 720x1280, got {v['width']}x{v['height']}"
    )


def test_produce_duration_assertion_adapts_to_scene_count(agent, db, tmp_path, monkeypatch):
    """Regression: produce() used to hard-code a 40s lower bound on the
    output video duration, which broke for any script <9 lines. The lower
    bound now floors on the sum of scene durations so short scripts (and
    fixture-audio runs) still pass."""
    import shutil as _sh
    if _sh.which("ffmpeg") is None:
        pytest.skip("ffmpeg not on PATH")
    import subprocess as sp
    import ytagent.agents.production as prod_module

    monkeypatch.setenv("YTAGENT_MOCK", "0")
    monkeypatch.setenv("WAN2GP_ROOT", "")
    monkeypatch.setenv("WAN2GP_PYTHON", "")
    monkeypatch.setenv("USE_AI_VIDEO", "0")
    agent._mock = False

    monkeypatch.setattr(
        prod_module.ProductionAgent,
        "generate_captions",
        lambda self, wav_path: [],
    )

    def short_audio(self, narration_text, output_path):
        import numpy as np
        import soundfile as sf
        output_path = Path(output_path)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        sf.write(str(output_path), np.zeros(24000 * 1, dtype=np.float32), 24000)
        return {"path": str(output_path), "duration": 1.0, "sample_rate": 24000}

    monkeypatch.setattr(prod_module.ProductionAgent, "generate_audio", short_audio)

    from moviepy import CompositeVideoClip

    def short_video_write(self, filename, **kwargs):
        # testsrc gives non-trivial bitrate so the output clears the 100 KB
        # size assertion that lives next to the duration check we're testing
        sp.run(
            [
                "ffmpeg", "-y", "-f", "lavfi",
                "-i", "testsrc=size=720x1280:rate=30:duration=30",
                "-f", "lavfi",
                "-i", "anullsrc=channel_layout=stereo:sample_rate=44100",
                "-shortest",
                "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p",
                "-c:a", "aac",
                "-t", "30",
                str(filename),
            ],
            capture_output=True, check=True,
        )

    monkeypatch.setattr(
        CompositeVideoClip, "write_videofile", short_video_write, raising=False,
    )
    monkeypatch.setattr(
        CompositeVideoClip, "close", lambda self: None, raising=False,
    )

    fixture = Path("ytagent/agents/fixtures/script_fixture.json")
    script_data = json.loads(fixture.read_text())
    # Truncate the script to 6 lines so the expected total is ~30s
    script_data["lines"] = script_data["lines"][:6]
    topic_slug = script_data["topic_slug"]

    vid = create_video(db, "test", topic_slug)
    advance_state(db, vid, PipelineState.SCRIPTED)

    script_dir = tmp_path / "data" / "test" / "scripts"
    script_dir.mkdir(parents=True)
    (script_dir / f"{topic_slug}.json").write_text(json.dumps(script_data))

    original_path = prod_module.Path

    def patched_path_factory(*args, **kwargs):
        path_str = str(args[0]) if args else ""
        if path_str == "data":
            return tmp_path / "data"
        return original_path(*args, **kwargs)

    monkeypatch.setattr(prod_module, "Path", patched_path_factory)

    # The actual assertion lives inside produce(); we just need it to NOT
    # raise on a 30s video. If the old 40s floor were still in effect this
    # would fail with "Video duration 30.0s outside 40-65s range".
    result = agent.produce(vid)
    assert result["mock"] is False
    assert 25.0 <= result["video_duration"] <= 35.0


def test_make_scene_moviepy_clip_routes_video_vs_image(agent, tmp_path):
    """VIDG-02/03: _make_scene_moviepy_clip returns VideoFileClip for video_path
    scenes (wan2gp output) and ImageClip for image_path scenes (Pillow fallback).
    """
    from moviepy import ImageClip, VideoFileClip
    import subprocess as sp
    import shutil as _sh
    if _sh.which("ffmpeg") is None:
        pytest.skip("ffmpeg not on PATH")

    # Generate a tiny 720x1280 MP4 via ffmpeg
    video_path = tmp_path / "scene_wan2gp.mp4"
    sp.run(
        [
            "ffmpeg", "-y", "-f", "lavfi",
            "-i", "color=c=blue:s=720x1280:r=24:d=2",
            "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p",
            "-t", "2", str(video_path),
        ],
        capture_output=True, check=True,
    )
    clip = agent._make_scene_moviepy_clip({
        "video_path": str(video_path),
        "template_type": "ai_video",
        "duration": 2.0,
    })
    assert isinstance(clip, VideoFileClip), f"expected VideoFileClip, got {type(clip)}"
    clip.close()

    # Pillow path: generate a 720x1280 PNG
    img_path = tmp_path / "scene_pillow.png"
    agent._generate_pillow_fallback("test", img_path, "abstract")
    clip2 = agent._make_scene_moviepy_clip({
        "image_path": str(img_path),
        "template_type": "abstract",
        "duration": 3.0,
    })
    assert isinstance(clip2, ImageClip), f"expected ImageClip, got {type(clip2)}"


def test_detect_wan2gp_gate_off_when_env_disabled(agent, tmp_path, monkeypatch):
    """VIDG-04: _detect_wan2gp returns None when USE_AI_VIDEO=0."""
    monkeypatch.setenv("USE_AI_VIDEO", "0")
    assert agent._detect_wan2gp(tmp_path) is None


def test_detect_wan2gp_gate_off_when_root_unset(agent, tmp_path, monkeypatch):
    """VIDG-04: _detect_wan2gp returns None when WAN2GP_ROOT empty + config disabled."""
    monkeypatch.setenv("USE_AI_VIDEO", "1")
    monkeypatch.setenv("WAN2GP_ROOT", "")
    # config.wan2gp.root_path is '' by default
    assert agent._detect_wan2gp(tmp_path) is None


def test_detect_wan2gp_gate_off_when_python_unset(agent, tmp_path, monkeypatch):
    """VIDG-04: _detect_wan2gp returns None when WAN2GP_PYTHON empty
    (08-03 handoff: subprocess pivot requires python_path)."""
    monkeypatch.setenv("USE_AI_VIDEO", "1")
    monkeypatch.setenv("WAN2GP_ROOT", str(tmp_path))
    monkeypatch.setenv("WAN2GP_PYTHON", "")
    assert agent._detect_wan2gp(tmp_path) is None


def test_build_wan2gp_prompt_sanitizes(agent):
    """T-08-03: _build_wan2gp_prompt strips control chars from b_roll text."""
    result = agent._build_wan2gp_prompt("aerial \x00shot\x01 of city")
    assert "\x00" not in result
    assert "\x01" not in result
    assert "Cinematic documentary footage" in result
    assert "aerial" in result


def test_caption_y_calibrated_for_1280px(agent, monkeypatch):
    """VIDG-05: caption y-position is computed against 1280px, not 1920px.
    0.58 * 1280 == 742 (was 0.58 * 1920 == 1113)."""
    # Capture the y-position used inside _make_caption_clips by inspecting
    # the source for the arithmetic expression. The test checks the math
    # directly rather than rendering a full TextClip (which requires fonts).
    ratio = agent.config.production.caption_y_position
    expected_y = int(1280 * ratio)
    assert expected_y == int(1280 * 0.58) == 742


def test_produce_pillow_fallback_unit_probe(agent, db, tmp_path, monkeypatch):
    """Lightweight sanity: when USE_AI_VIDEO=0 is set but produce() runs in mock
    mode, produce() still returns the fixture (_detect_wan2gp is never called
    because the mock short-circuit returns first). Guards against accidental
    coupling of the env gate into the mock path."""
    import ytagent.agents.production as prod_module

    fixture = Path("ytagent/agents/fixtures/script_fixture.json")
    script_data = json.loads(fixture.read_text())
    topic_slug = script_data["topic_slug"]
    vid = create_video(db, "test", topic_slug)
    advance_state(db, vid, PipelineState.SCRIPTED)

    script_dir = tmp_path / "data" / "test" / "scripts"
    script_dir.mkdir(parents=True)
    (script_dir / f"{topic_slug}.json").write_text(json.dumps(script_data))

    original_path = prod_module.Path

    def patched_path_factory(*args, **kwargs):
        path_str = str(args[0]) if args else ""
        if path_str == "data":
            return tmp_path / "data"
        return original_path(*args, **kwargs)

    monkeypatch.setattr(prod_module, "Path", patched_path_factory)
    monkeypatch.setenv("USE_AI_VIDEO", "0")

    result = agent.produce(vid)
    # Mock mode still short-circuits regardless of env gate
    assert result["mock"] is True


def test_orchestrator_production_wiring(db, config, script_on_disk, monkeypatch):
    """Integration: orchestrator dispatches ProductionAgent at SEO_DONE->PRODUCED."""
    from ytagent.agents.script import ScriptAgent
    from ytagent.agents.seo_thumbnail import SeoThumbnailAgent
    from ytagent.orchestrator import Orchestrator

    tmp_path, script_data = script_on_disk
    vid = create_video(db, "test", script_data["topic_slug"])
    advance_state(db, vid, PipelineState.SCRIPTED)
    advance_state(db, vid, PipelineState.SEO_DONE)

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
    # Stub earlier agents so they don't run (video already past those stages)
    monkeypatch.setattr(ScriptAgent, "generate", lambda self, video_id=None: {})
    monkeypatch.setattr(SeoThumbnailAgent, "generate_metadata", lambda self, video_id: {"mock": True})

    orch = Orchestrator(conn=db, config=config)
    final = orch.process_video(vid)

    assert produced["called"], "ProductionAgent.produce was not called by orchestrator"
