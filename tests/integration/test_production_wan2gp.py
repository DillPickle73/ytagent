"""Phase 8 integration tests -- GPU + wan2gp REQUIRED.

Run with:
    pytest tests/integration/test_production_wan2gp.py -m integration -x

These tests are marked ``@pytest.mark.integration`` (see ``pytest.ini``) and
additionally guarded by ``requires_gpu`` + ``requires_wan2gp`` skipif markers
so they cleanly SKIP on machines without a CUDA GPU or ``WAN2GP_ROOT``.

Coverage:
    - test_final_video_valid     : VIDG-03 + VIDG-05 (720x1280, audio, 50-62s)
    - test_scene_clips_are_wan2gp: VIDG-02 (per-line ~10s MP4s)
    - test_no_gpu_leak           : SC4 (VRAM delta < 50 MB after produce())
"""
import json
import os
import subprocess
from pathlib import Path

import pytest

pytestmark = pytest.mark.integration


def _cuda_available() -> bool:
    try:
        import torch
        return bool(torch.cuda.is_available())
    except ImportError:
        return False


def _wan2gp_available() -> bool:
    root = os.getenv("WAN2GP_ROOT", "")
    if not root:
        return False
    return (Path(root) / "wgp.py").is_file()


requires_gpu = pytest.mark.skipif(
    not _cuda_available(), reason="CUDA GPU not available"
)
requires_wan2gp = pytest.mark.skipif(
    not _wan2gp_available(), reason="WAN2GP_ROOT not set or invalid"
)


def _run_produce(tmp_path, monkeypatch):
    """Shared helper: build a real non-mock agent and run produce() against the
    demo script fixture under tmp_path."""
    import ytagent.agents.production as prod_module
    from ytagent.agents.production import ProductionAgent
    from ytagent.config.loader import load_config
    from ytagent.db.schema import init_db
    from ytagent.db.state_machine import (
        PipelineState,
        advance_state,
        create_video,
    )

    monkeypatch.setenv("YTAGENT_MOCK", "0")
    monkeypatch.setenv("USE_AI_VIDEO", "1")
    config = load_config("config.yaml")
    db = init_db(":memory:")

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

    agent = ProductionAgent(conn=db, config=config, channel_id="test")
    agent._mock = False
    return agent.produce(vid)


@pytest.fixture
def produce_result(tmp_path, monkeypatch):
    """Run a real non-mock produce() once; share the result across tests in
    this module via fixture reuse."""
    return _run_produce(tmp_path, monkeypatch)


@requires_gpu
@requires_wan2gp
def test_final_video_valid(produce_result):
    """VIDG-03 + VIDG-05: final MP4 is 720x1280 with audio, 50-62s."""
    path = produce_result["video_path"]
    probe = subprocess.run(
        [
            "ffprobe", "-v", "quiet", "-print_format", "json",
            "-show_streams", "-show_format", path,
        ],
        capture_output=True, text=True, check=True,
    )
    data = json.loads(probe.stdout)
    vstreams = [s for s in data["streams"] if s["codec_type"] == "video"]
    astreams = [s for s in data["streams"] if s["codec_type"] == "audio"]
    assert vstreams, "no video stream"
    assert astreams, "no audio stream"
    assert (vstreams[0]["width"], vstreams[0]["height"]) == (720, 1280)
    duration = float(data["format"]["duration"])
    assert 50.0 <= duration <= 62.0, f"duration {duration} outside 50-62s"


@requires_gpu
@requires_wan2gp
def test_scene_clips_are_wan2gp(produce_result, tmp_path):
    """VIDG-02: each script line produced its own ~10s wan2gp clip."""
    scenes_dirs = list((tmp_path / "data").rglob("*_scenes"))
    assert scenes_dirs, "no scenes dir found"
    scene_dir = scenes_dirs[0]
    mp4s = sorted(scene_dir.glob("scene_*.mp4"))
    assert len(mp4s) >= 3, f"expected >=3 wan2gp clips, got {len(mp4s)}"
    for mp4 in mp4s:
        assert mp4.stat().st_size > 100_000, f"{mp4} too small"
        probe = subprocess.run(
            [
                "ffprobe", "-v", "quiet", "-print_format", "json",
                "-show_format", str(mp4),
            ],
            capture_output=True, text=True, check=True,
        )
        d = float(json.loads(probe.stdout)["format"]["duration"])
        assert 9.0 <= d <= 11.5, f"{mp4} duration {d} not ~10s"


@requires_gpu
@requires_wan2gp
def test_no_gpu_leak(tmp_path, monkeypatch, gpu_memory_baseline):
    """SC4: After produce() returns, VRAM delta < 50 MB."""
    _run_produce(tmp_path, monkeypatch)

    # Force a final empty_cache then compute delta directly (the
    # gpu_memory_baseline fixture's teardown also computes this, but we
    # assert inside the test body so a regression surfaces here, not in
    # the teardown trace).
    try:
        import torch
        if torch.cuda.is_available():
            torch.cuda.empty_cache()
            current = torch.cuda.memory_allocated()
            delta_mb = (current - gpu_memory_baseline.before) / (1024 * 1024)
            assert delta_mb < 50, f"VRAM leak: {delta_mb:.1f} MB after produce()"
    except ImportError:
        pytest.skip("torch not installed")
