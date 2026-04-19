"""Subprocess integration tests for wan2gp_client + _wan2gp_worker.

Spawns a REAL Python subprocess running the actual ``_wan2gp_worker.py``
module against a fake ``shared.api`` package. This exercises the full
IPC pipeline -- including the fd-1 silencer that pure-mock unit tests
cannot reach (FakePopen replaces subprocess.Popen entirely).

Bug classes these tests catch that the existing FakePopen suite misses:
  - fd-1 stdout banner pollution (silencer regression). The fake
    shared.api writes banners via ``os.write(1, ...)`` -- the exact
    mechanism wan2gp uses for "Powered by WanGP" + "[GGUF][llama.cpp
    CUDA]" output. If the silencer in _wan2gp_worker.py is broken, the
    parent's first JSON read fails and Wan2gpUnavailable fires.
  - generation_timeout_s vs. real wall-clock latency. Mocked stdout
    reads return instantly, so the FakePopen tests never exercise the
    threaded reader's timeout path. This caught the 600s-too-low bug
    against the real LTX-2 ~11min/clip latency on RTX 5060 Ti hardware.
  - End-to-end Popen + stdin/stdout pipe + JSON line protocol with
    Python's actual buffering, encoding, and process-spawn semantics.

These tests do NOT require wan2gp installed, GPU, or any external
services -- the fake shared.api is pure Python stdlib. Total runtime
~3-4s on Windows.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

from ytagent.agents.wan2gp_client import Wan2gpClient, Wan2gpUnavailable


# ----------------------------------------------------------------------
# Fake `shared.api` source -- written into the test wan2gp_root at fixture
# setup time. The real _wan2gp_worker.py imports this verbatim.
# ----------------------------------------------------------------------

_FAKE_SHARED_API = '''"""Fake wan2gp shared.api for subprocess integration tests."""
import os
import time
from pathlib import Path


# Banner via fd-1: emulates wan2gp's actual import-time behavior.
# If the silencer in _wan2gp_worker.py is broken, these bytes leak into
# the JSON IPC channel and the parent's first read fails.
os.write(1, b"[GGUF][llama.cpp CUDA] fake banner from shared.api import\\n")
os.write(1, b"Powered by WanGP (fake test fixture)\\n")


def init(root, output_dir=None):
    """Stand-in for wan2gp.shared.api.init."""
    os.write(1, b"fake init() banner via fd-1\\n")
    return _FakeSession(root, output_dir)


class _FakeSession:
    def __init__(self, root, output_dir):
        self.root = root
        self.output_dir = output_dir or "."

    def run_task(self, settings):
        """Mimic LTX-2 generation: emit banner, sleep, write a dummy MP4."""
        os.write(1, b"fake run_task() banner via fd-1\\n")
        latency_s = float(os.environ.get("WAN2GP_FAKE_LATENCY_S", "0.1"))
        time.sleep(latency_s)
        out = Path(self.output_dir)
        out.mkdir(parents=True, exist_ok=True)
        f = out / f"fake_{os.getpid()}_{int(time.monotonic_ns())}.mp4"
        f.write_bytes(b"\\x00" * 1024)  # dummy MP4 payload
        return _FakeResult([str(f)])


class _FakeResult:
    def __init__(self, generated_files):
        self.success = True
        self.generated_files = generated_files
'''


# ----------------------------------------------------------------------
# Fixtures
# ----------------------------------------------------------------------

@pytest.fixture
def fake_wan2gp_install(tmp_path):
    """Build a minimal fake wan2gp install dir.

    Layout:
        {tmp}/wan2gp_install/
            wgp.py                      (marker file for T-08-02 validation)
            defaults/ltx2_distilled.json (model preset for _load_model_preset)
            shared/__init__.py
            shared/api.py               (the fake the worker actually imports)
    """
    root = tmp_path / "wan2gp_install"
    root.mkdir()
    (root / "wgp.py").write_text("# marker for T-08-02 path validation\n")

    defaults = root / "defaults"
    defaults.mkdir()
    (defaults / "ltx2_distilled.json").write_text(json.dumps({
        "model": {
            "name": "LTX-2 Distilled",
            "architecture": "ltx2_19B",
            "preload_URLs": "ltx2_19B",
        },
        "prompt": "(default)",
        "num_inference_steps": 8,
        "video_length": 121,
    }))

    shared = root / "shared"
    shared.mkdir()
    (shared / "__init__.py").write_text("")
    (shared / "api.py").write_text(_FAKE_SHARED_API)
    return root


@pytest.fixture
def out_dir(tmp_path):
    d = tmp_path / "scenes"
    d.mkdir()
    return d


# ----------------------------------------------------------------------
# Test 1: silencer holds across real subprocess boundary
# ----------------------------------------------------------------------

def test_real_subprocess_handshake_with_fd1_banners_silenced(
    fake_wan2gp_install, out_dir, monkeypatch
):
    """Banner-on-import (fd-1 write) must NOT pollute the JSON IPC channel.

    The fake shared.api writes 3 banners via ``os.write(1, ...)`` -- on
    import, in init(), and in run_task(). All three timing windows are
    wrapped by the silencer in _wan2gp_worker.py. If any wrap is removed
    or weakened (e.g. swapping back to contextlib.redirect_stdout, which
    only affects sys.stdout, not fd-1), the banner bytes interleave with
    the JSON line protocol and connect() raises Wan2gpUnavailable with a
    JSON decode error.
    """
    monkeypatch.setenv("WAN2GP_FAKE_LATENCY_S", "0.05")

    c = Wan2gpClient(
        root=str(fake_wan2gp_install),
        output_dir=str(out_dir),
        python_path=sys.executable,
        connect_timeout_s=20.0,
        generation_timeout_s=10.0,
    )
    c.connect()  # raises Wan2gpUnavailable if any banner leaked into stdout

    try:
        clip_path = c.generate_clip(
            prompt="documentary shot of a city skyline at dusk",
            output_path=out_dir / "scene_0.mp4",
        )
        assert clip_path.exists(), "wan2gp claimed success but file missing"
        assert clip_path.stat().st_size > 0, "wan2gp produced empty clip"
    finally:
        c.close()


# ----------------------------------------------------------------------
# Test 2: timeout shorter than worker latency raises Wan2gpUnavailable
# ----------------------------------------------------------------------

def test_real_subprocess_generation_timeout_below_latency_raises(
    fake_wan2gp_install, out_dir, monkeypatch
):
    """generation_timeout_s shorter than worker latency must surface as a timeout.

    Regression: the FakePopen suite returns stdout lines instantly, so
    the threaded-reader timeout path in _recv() was never exercised
    against real wall-clock. This test forces a real 2s sleep in the
    fake worker and a 0.5s client timeout -- proving the timeout fires
    cleanly without leaking the worker process.
    """
    monkeypatch.setenv("WAN2GP_FAKE_LATENCY_S", "2.0")

    c = Wan2gpClient(
        root=str(fake_wan2gp_install),
        output_dir=str(out_dir),
        python_path=sys.executable,
        connect_timeout_s=20.0,
        generation_timeout_s=0.5,  # well below 2s latency
    )
    c.connect()
    try:
        with pytest.raises(Wan2gpUnavailable, match="timed out"):
            c.generate_clip(
                prompt="cinematic still",
                output_path=out_dir / "scene_x.mp4",
            )
    finally:
        c.close()


# ----------------------------------------------------------------------
# Test 3: timeout comfortably above latency completes cleanly
# ----------------------------------------------------------------------

def test_real_subprocess_generation_timeout_above_latency_succeeds(
    fake_wan2gp_install, out_dir, monkeypatch
):
    """Sanity inverse: when timeout > latency, generate_clip succeeds.

    Pairs with the timeout-too-low test to bracket the real-clock
    boundary the FakePopen suite cannot reach.
    """
    monkeypatch.setenv("WAN2GP_FAKE_LATENCY_S", "0.2")

    c = Wan2gpClient(
        root=str(fake_wan2gp_install),
        output_dir=str(out_dir),
        python_path=sys.executable,
        connect_timeout_s=20.0,
        generation_timeout_s=5.0,
    )
    c.connect()
    try:
        clip = c.generate_clip(
            prompt="wide aerial shot",
            output_path=out_dir / "scene_0.mp4",
        )
        assert clip.exists()
        assert clip.stat().st_size > 0
    finally:
        c.close()


# ----------------------------------------------------------------------
# Test 4: settings dict round-trips correctly through real stdin pipe
# ----------------------------------------------------------------------

def test_real_subprocess_settings_dict_includes_required_keys(
    fake_wan2gp_install, out_dir, monkeypatch
):
    """Verify the settings payload sent to the worker carries the keys
    that wgp.py::validate_task requires (model_type + model object).

    Caught a real bug in this codebase where ``model_type`` was missing
    from the settings dict and every task was rejected with
    ``[SKIP] No model_type specified``. A pure-mock test would only
    verify what we wrote; this test additionally proves that what we
    wrote round-trips through real stdin and is parsed by a real worker.
    """
    monkeypatch.setenv("WAN2GP_FAKE_LATENCY_S", "0.05")

    # Hijack the fake shared.api so run_task captures settings to a file
    # we can inspect after the call.
    capture_path = out_dir / "captured_settings.json"
    capture_api = (
        _FAKE_SHARED_API
        .replace(
            "return _FakeResult([str(f)])",
            f"Path(r'{capture_path.as_posix()}').write_text("
            "__import__('json').dumps(settings))\n        "
            "return _FakeResult([str(f)])",
        )
    )
    (fake_wan2gp_install / "shared" / "api.py").write_text(capture_api)

    c = Wan2gpClient(
        root=str(fake_wan2gp_install),
        output_dir=str(out_dir),
        python_path=sys.executable,
        connect_timeout_s=20.0,
        generation_timeout_s=10.0,
        video_length=121,
    )
    c.connect()
    try:
        c.generate_clip("test prompt", out_dir / "scene_0.mp4")
    finally:
        c.close()

    assert capture_path.exists(), "fake worker did not capture settings"
    settings = json.loads(capture_path.read_text())
    assert settings["model_type"] == "ltx2_distilled"
    assert isinstance(settings["model"], dict)
    assert settings["model"].get("architecture") in {"ltx2_19B", "ltx2_distilled"}
    assert settings["video_length"] == 121
    assert settings["prompt"] == "test prompt"
    assert settings["resolution"] == "720x1280"
