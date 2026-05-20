"""Unit tests for ytagent/tools/vram.py — llama-server VRAM unload."""
import subprocess
from unittest.mock import patch, MagicMock

from ytagent.tools.vram import unload_llm


def test_disabled_returns_true_without_subprocess():
    """enabled=False skips subprocess entirely and reports success."""
    with patch("ytagent.tools.vram.subprocess.run") as mock_run:
        assert unload_llm(enabled=False, timeout_s=10.0) is True
        mock_run.assert_not_called()


def test_success_returns_true():
    """A clean exit from the PowerShell kill returns True."""
    fake = MagicMock(returncode=0, stdout="", stderr="")
    with patch("ytagent.tools.vram.subprocess.run", return_value=fake) as mock_run:
        assert unload_llm(enabled=True, timeout_s=10.0, port=8080) is True
        args, kwargs = mock_run.call_args
        assert args[0][0] == "powershell"
        assert "8080" in " ".join(args[0])
        assert kwargs["timeout"] == 10.0
        assert kwargs["check"] is False


def test_missing_powershell_returns_false():
    """FileNotFoundError (powershell not on PATH) is caught and returns False."""
    with patch(
        "ytagent.tools.vram.subprocess.run",
        side_effect=FileNotFoundError("[WinError 2] cannot find powershell"),
    ):
        assert unload_llm(enabled=True, timeout_s=10.0) is False


def test_timeout_returns_false():
    """subprocess.TimeoutExpired is caught and returns False."""
    with patch(
        "ytagent.tools.vram.subprocess.run",
        side_effect=subprocess.TimeoutExpired(cmd=["powershell"], timeout=1.0),
    ):
        assert unload_llm(enabled=True, timeout_s=1.0) is False


def test_nonzero_exit_returns_false():
    """Nonzero return code reports failure without raising."""
    fake = MagicMock(returncode=1, stdout="", stderr="access denied")
    with patch("ytagent.tools.vram.subprocess.run", return_value=fake):
        assert unload_llm(enabled=True, timeout_s=10.0) is False


def test_custom_port_in_command():
    """The configured port is embedded in the PowerShell command."""
    fake = MagicMock(returncode=0, stdout="", stderr="")
    with patch("ytagent.tools.vram.subprocess.run", return_value=fake) as mock_run:
        unload_llm(enabled=True, timeout_s=10.0, port=9999)
        args, _ = mock_run.call_args
        assert "9999" in " ".join(args[0])
