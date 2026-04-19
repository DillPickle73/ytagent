"""VIDG-01 + T-08-01/02/03/04 coverage for ytagent/agents/wan2gp_client.py.

The subprocess is mocked end-to-end: ``subprocess.Popen`` is replaced with a
FakePopen class whose stdout yields pre-programmed JSON lines. No wan2gp
install, no real child process, no GPU -- ``pytest -x`` runs in seconds.
"""
import io
import json
import subprocess

import pytest

from ytagent.agents import wan2gp_client as mod
from ytagent.agents.wan2gp_client import (
    Wan2gpClient,
    Wan2gpUnavailable,
    sanitize_wan2gp_prompt,
)


# ==================================================================
# FakePopen -- simulates the worker's end of the pipe
# ==================================================================

class _FakeStdout:
    """Line-buffered stdout that feeds from a Python list."""

    def __init__(self, lines):
        self._iter = iter(lines)
        self._closed = False

    def readline(self):
        try:
            return next(self._iter)
        except StopIteration:
            self._closed = True
            return ""  # EOF


class _FakeStdin:
    def __init__(self):
        self.writes = []
        self.closed = False

    def write(self, data):
        if self.closed:
            raise BrokenPipeError("stdin closed")
        self.writes.append(data)
        return len(data)

    def flush(self):
        pass

    def close(self):
        self.closed = True


class FakePopen:
    """Drop-in replacement for subprocess.Popen for unit testing."""

    # Class-level recorder for the most recent spawn
    last_args = None
    last_kwargs = None
    response_lines = []

    def __init__(self, args, **kwargs):
        FakePopen.last_args = list(args)
        FakePopen.last_kwargs = dict(kwargs)
        self.stdin = _FakeStdin()
        self.stdout = _FakeStdout(self._response_queue())
        self.stderr = io.StringIO("")
        self.returncode = None
        self._terminated = False
        self._killed = False

    @classmethod
    def _response_queue(cls):
        return list(getattr(cls, "response_lines", []))

    def poll(self):
        return self.returncode

    def wait(self, timeout=None):
        if self.returncode is None:
            self.returncode = 0
        return self.returncode

    def terminate(self):
        self._terminated = True
        self.returncode = -15

    def kill(self):
        self._killed = True
        self.returncode = -9


@pytest.fixture
def fake_popen(monkeypatch):
    """Swap subprocess.Popen in the wan2gp_client module for FakePopen."""
    FakePopen.last_args = None
    FakePopen.last_kwargs = None
    FakePopen.response_lines = []
    monkeypatch.setattr(mod.subprocess, "Popen", FakePopen)
    return FakePopen


@pytest.fixture
def fake_wan2gp_root(tmp_path):
    """Make tmp_path look like a valid wan2gp root: contains wgp.py + defaults."""
    (tmp_path / "wgp.py").write_text("# marker file")
    defaults = tmp_path / "defaults"
    defaults.mkdir()
    (defaults / "ltx2_distilled.json").write_text(json.dumps({
        "model": {
            "name": "LTX-2 Distilled",
            "architecture": "ltx2_19B",
            "preload_URLs": "ltx2_19B",
            "ltx2_pipeline": "distilled",
        },
        "prompt": "(default)",
        "num_inference_steps": 8,
        "video_length": 241,
    }))
    return tmp_path


@pytest.fixture
def fake_python(tmp_path):
    """Any existing file works as a stand-in python.exe for path validation."""
    p = tmp_path / "fake-python.exe"
    p.write_bytes(b"MZ\x90\x00")  # minimal PE marker, not actually executed
    return p


# ==================================================================
# T-08-03: sanitize_wan2gp_prompt
# ==================================================================

def test_sanitize_strips_control_chars():
    assert sanitize_wan2gp_prompt("hello\x00\x01\x02world") == "helloworld"


def test_sanitize_preserves_tab_and_newline():
    assert sanitize_wan2gp_prompt("line1\nline2\ttabbed") == "line1\nline2\ttabbed"


def test_sanitize_caps_length_at_200():
    assert len(sanitize_wan2gp_prompt("x" * 500)) == 200


def test_sanitize_leaves_safe_text_unchanged():
    assert sanitize_wan2gp_prompt("Cinematic wide shot of a city at dusk.") == \
        "Cinematic wide shot of a city at dusk."


def test_sanitize_handles_none_and_empty():
    assert sanitize_wan2gp_prompt(None) == ""
    assert sanitize_wan2gp_prompt("") == ""


# ==================================================================
# T-08-01: connect fails closed on bad/missing WAN2GP_ROOT
# ==================================================================

def test_connect_fails_gracefully_on_empty_root(tmp_path, fake_python):
    c = Wan2gpClient(root="", python_path=str(fake_python),
                     output_dir=str(tmp_path))
    with pytest.raises(Wan2gpUnavailable, match="WAN2GP_ROOT is empty"):
        c.connect()


def test_connect_fails_gracefully_on_missing_root(tmp_path, fake_python):
    c = Wan2gpClient(
        root=str(tmp_path / "does-not-exist"),
        python_path=str(fake_python),
        output_dir=str(tmp_path),
    )
    with pytest.raises(Wan2gpUnavailable, match="does not exist"):
        c.connect()


def test_connect_fails_gracefully_on_empty_python(fake_wan2gp_root, tmp_path):
    c = Wan2gpClient(root=str(fake_wan2gp_root), python_path="",
                     output_dir=str(tmp_path))
    with pytest.raises(Wan2gpUnavailable, match="WAN2GP_PYTHON"):
        c.connect()


def test_connect_fails_gracefully_on_missing_python(fake_wan2gp_root, tmp_path):
    c = Wan2gpClient(
        root=str(fake_wan2gp_root),
        python_path=str(tmp_path / "no-such-python.exe"),
        output_dir=str(tmp_path),
    )
    with pytest.raises(Wan2gpUnavailable, match="does not exist"):
        c.connect()


# ==================================================================
# T-08-02: path-traversal rejection -- root missing wgp.py
# ==================================================================

def test_wan2gp_root_traversal_rejected(tmp_path, fake_python):
    fake_root = tmp_path / "attacker-dir"
    fake_root.mkdir()
    (fake_root / "not_wgp.py").write_text("# decoy")
    c = Wan2gpClient(
        root=str(fake_root),
        python_path=str(fake_python),
        output_dir=str(tmp_path),
    )
    with pytest.raises(Wan2gpUnavailable, match="wgp.py"):
        c.connect()


# ==================================================================
# T-08-04: subprocess is invoked with list argv, shell=False
# ==================================================================

def test_popen_is_invoked_with_list_args(fake_wan2gp_root, fake_python, fake_popen, tmp_path):
    fake_popen.response_lines = [json.dumps({"status": "ok", "op": "init"}) + "\n"]
    c = Wan2gpClient(
        root=str(fake_wan2gp_root),
        python_path=str(fake_python),
        output_dir=str(tmp_path),
    )
    c.connect()
    args = fake_popen.last_args
    assert isinstance(args, list)
    assert args[0] == str(fake_python.resolve())
    assert args[1] == "-u"
    assert args[2].endswith("_wan2gp_worker.py")
    assert args[3] == str(fake_wan2gp_root.resolve())
    kwargs = fake_popen.last_kwargs
    # shell kwarg, if present, must be falsy
    assert not kwargs.get("shell", False)
    assert kwargs.get("stdin") == subprocess.PIPE
    assert kwargs.get("stdout") == subprocess.PIPE


# ==================================================================
# Connect success + resolutions.json self-heal
# ==================================================================

def test_connect_success_and_init_message(fake_wan2gp_root, fake_python, fake_popen, tmp_path):
    fake_popen.response_lines = [json.dumps({"status": "ok", "op": "init"}) + "\n"]
    c = Wan2gpClient(
        root=str(fake_wan2gp_root),
        python_path=str(fake_python),
        output_dir=str(tmp_path / "out"),
    )
    c.connect()
    # First write to worker stdin must be an init op JSON line
    assert c._popen.stdin.writes
    first = json.loads(c._popen.stdin.writes[0])
    assert first["op"] == "init"
    assert first["root"] == str(fake_wan2gp_root.resolve())
    assert first["output_dir"] == str(tmp_path / "out")


def test_connect_fails_on_error_init_response(fake_wan2gp_root, fake_python, fake_popen, tmp_path):
    fake_popen.response_lines = [json.dumps({
        "status": "error", "op": "init",
        "errors": ["CUDA OOM during model load"],
    }) + "\n"]
    c = Wan2gpClient(root=str(fake_wan2gp_root), python_path=str(fake_python),
                     output_dir=str(tmp_path))
    with pytest.raises(Wan2gpUnavailable, match="CUDA OOM"):
        c.connect()


def test_connect_fails_on_worker_eof(fake_wan2gp_root, fake_python, fake_popen, tmp_path):
    fake_popen.response_lines = []  # immediate EOF
    c = Wan2gpClient(root=str(fake_wan2gp_root), python_path=str(fake_python),
                     output_dir=str(tmp_path))
    with pytest.raises(Wan2gpUnavailable, match="closed stdout"):
        c.connect()


def test_connect_writes_portrait_resolution_json(fake_wan2gp_root, fake_python, fake_popen, tmp_path):
    fake_popen.response_lines = [json.dumps({"status": "ok", "op": "init"}) + "\n"]
    res_file = fake_wan2gp_root / "resolutions.json"
    assert not res_file.exists()
    c = Wan2gpClient(
        root=str(fake_wan2gp_root),
        python_path=str(fake_python),
        output_dir=str(tmp_path),
        resolution="720x1280",
    )
    c.connect()
    assert res_file.is_file()
    rows = json.loads(res_file.read_text(encoding="utf-8"))
    assert any(row[1] == "720x1280" for row in rows)
    # Second connect: does NOT duplicate the entry
    fake_popen.response_lines = [json.dumps({"status": "ok", "op": "init"}) + "\n"]
    count_before = sum(1 for row in rows if row[1] == "720x1280")
    c2 = Wan2gpClient(
        root=str(fake_wan2gp_root),
        python_path=str(fake_python),
        output_dir=str(tmp_path),
        resolution="720x1280",
    )
    c2.connect()
    rows2 = json.loads(res_file.read_text(encoding="utf-8"))
    count_after = sum(1 for row in rows2 if row[1] == "720x1280")
    assert count_after == count_before


# ==================================================================
# generate_clip success + failure
# ==================================================================

def test_generate_clip_moves_file_on_success(fake_wan2gp_root, fake_python, fake_popen, tmp_path):
    # Pre-create the file the worker will claim to have produced
    fake_mp4 = tmp_path / "wan2gp_scratch.mp4"
    fake_mp4.write_bytes(b"\x00" * 1024)
    fake_popen.response_lines = [
        json.dumps({"status": "ok", "op": "init"}) + "\n",
        json.dumps({"status": "ok", "op": "run_task",
                    "generated_files": [str(fake_mp4)]}) + "\n",
    ]
    c = Wan2gpClient(
        root=str(fake_wan2gp_root),
        python_path=str(fake_python),
        output_dir=str(tmp_path),
    )
    c.connect()
    out_path = tmp_path / "scene_0.mp4"
    returned = c.generate_clip(prompt="documentary shot", output_path=out_path)

    assert returned == out_path
    assert out_path.exists()
    assert not fake_mp4.exists()  # moved, not copied

    # The second stdin write must be the run_task op with the expected keys
    run_task_msg = json.loads(c._popen.stdin.writes[1])
    assert run_task_msg["op"] == "run_task"
    s = run_task_msg["settings"]
    assert s["prompt"] == "documentary shot"
    assert s["resolution"] == "720x1280"
    assert s["video_length"] == 121          # tuned from 241 for Shorts pacing
    # 08-01 correction: `model` is an OBJECT, not the string "ltx2_distilled"
    assert isinstance(s["model"], dict)
    assert s["model"].get("architecture") in {"ltx2_19B", "ltx2_distilled"}


def test_generate_clip_raises_on_error_response(fake_wan2gp_root, fake_python, fake_popen, tmp_path):
    fake_popen.response_lines = [
        json.dumps({"status": "ok", "op": "init"}) + "\n",
        json.dumps({"status": "error", "op": "run_task",
                    "errors": ["CUDA OOM"]}) + "\n",
    ]
    c = Wan2gpClient(
        root=str(fake_wan2gp_root),
        python_path=str(fake_python),
        output_dir=str(tmp_path),
    )
    c.connect()
    with pytest.raises(RuntimeError, match="CUDA OOM"):
        c.generate_clip("prompt", tmp_path / "scene.mp4")


def test_generate_clip_before_connect_raises(tmp_path):
    c = Wan2gpClient(root=str(tmp_path), python_path=str(tmp_path / "p.exe"),
                     output_dir=str(tmp_path))
    with pytest.raises(RuntimeError, match="before connect"):
        c.generate_clip("prompt", tmp_path / "out.mp4")


def test_generate_clip_sanitizes_prompt(fake_wan2gp_root, fake_python, fake_popen, tmp_path):
    fake_mp4 = tmp_path / "scratch.mp4"
    fake_mp4.write_bytes(b"\x00")
    fake_popen.response_lines = [
        json.dumps({"status": "ok", "op": "init"}) + "\n",
        json.dumps({"status": "ok", "op": "run_task",
                    "generated_files": [str(fake_mp4)]}) + "\n",
    ]
    c = Wan2gpClient(
        root=str(fake_wan2gp_root),
        python_path=str(fake_python),
        output_dir=str(tmp_path),
    )
    c.connect()
    c.generate_clip(
        prompt="evil\x00\x01input" + ("x" * 500),
        output_path=tmp_path / "out.mp4",
    )
    run_task_msg = json.loads(c._popen.stdin.writes[1])
    assert "\x00" not in run_task_msg["settings"]["prompt"]
    assert "\x01" not in run_task_msg["settings"]["prompt"]
    assert len(run_task_msg["settings"]["prompt"]) <= 200


# ==================================================================
# close: idempotent + termination escalation
# ==================================================================

def test_close_sends_close_op_and_idempotent(fake_wan2gp_root, fake_python, fake_popen, tmp_path):
    fake_popen.response_lines = [json.dumps({"status": "ok", "op": "init"}) + "\n"]
    c = Wan2gpClient(
        root=str(fake_wan2gp_root),
        python_path=str(fake_python),
        output_dir=str(tmp_path),
    )
    c.connect()
    popen_ref = c._popen
    c.close()
    # A close op JSON line was written to worker stdin
    assert any(json.loads(line).get("op") == "close"
               for line in popen_ref.stdin.writes)
    # Second close is a no-op
    c.close()


def test_close_before_connect_is_noop(tmp_path):
    c = Wan2gpClient(root=str(tmp_path), python_path=str(tmp_path / "p.exe"),
                     output_dir=str(tmp_path))
    c.close()  # must not raise


def test_close_kill_escalates_on_timeout(fake_wan2gp_root, fake_python, fake_popen, tmp_path, monkeypatch):
    # Isolate state per-instance to avoid cross-test pollution of class attrs.
    fake_popen.response_lines = [json.dumps({"status": "ok", "op": "init"}) + "\n"]

    class _StubbornPopen(FakePopen):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            self._wait_calls = 0  # instance-scoped

        def wait(self, timeout=None):
            self._wait_calls += 1
            if self._wait_calls == 1:
                # polite wait times out -> close() must escalate to terminate()
                raise subprocess.TimeoutExpired(cmd="", timeout=timeout or 0)
            # terminate-wait (and any subsequent kill-wait) succeeds
            self.returncode = -15
            return self.returncode

    _StubbornPopen.response_lines = fake_popen.response_lines
    monkeypatch.setattr(mod.subprocess, "Popen", _StubbornPopen)
    c = Wan2gpClient(
        root=str(fake_wan2gp_root),
        python_path=str(fake_python),
        output_dir=str(tmp_path),
        close_timeout_s=0.1,
    )
    c.connect()
    popen_ref = c._popen
    c.close()
    assert popen_ref._terminated is True
    assert popen_ref._wait_calls >= 2  # polite wait + terminate wait
