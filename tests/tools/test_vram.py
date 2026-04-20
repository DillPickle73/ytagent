"""Unit tests for ytagent/tools/vram.py — LM Studio unload wrapper."""
import subprocess
from unittest.mock import patch, MagicMock

import pytest

from ytagent.tools.vram import unload_lm_studio_model


def test_disabled_returns_true_without_subprocess():
    """enabled=False skips subprocess entirely and reports success."""
    with patch("ytagent.tools.vram.subprocess.run") as mock_run:
        assert unload_lm_studio_model(enabled=False, timeout_s=10.0) is True
        mock_run.assert_not_called()


def test_success_returns_true():
    """A clean exit from `lms unload --all` returns True."""
    fake = MagicMock(returncode=0, stdout="Unloaded 1 model", stderr="")
    with patch("ytagent.tools.vram.subprocess.run", return_value=fake) as mock_run:
        assert unload_lm_studio_model(enabled=True, timeout_s=10.0) is True
        args, kwargs = mock_run.call_args
        assert args[0][0] == "lms"
        assert "unload" in args[0]
        assert kwargs["timeout"] == 10.0
        assert kwargs["check"] is False


def test_missing_lms_returns_false():
    """FileNotFoundError (lms not on PATH) is caught and returns False."""
    with patch(
        "ytagent.tools.vram.subprocess.run",
        side_effect=FileNotFoundError("[WinError 2] cannot find lms"),
    ):
        assert unload_lm_studio_model(enabled=True, timeout_s=10.0) is False


def test_timeout_returns_false():
    """subprocess.TimeoutExpired is caught and returns False."""
    with patch(
        "ytagent.tools.vram.subprocess.run",
        side_effect=subprocess.TimeoutExpired(cmd=["lms"], timeout=1.0),
    ):
        assert unload_lm_studio_model(enabled=True, timeout_s=1.0) is False


def test_nonzero_exit_returns_false():
    """Nonzero return code reports failure without raising."""
    fake = MagicMock(returncode=1, stdout="", stderr="no model loaded")
    with patch("ytagent.tools.vram.subprocess.run", return_value=fake):
        assert unload_lm_studio_model(enabled=True, timeout_s=10.0) is False


def test_specific_model_passed_when_provided():
    """When `model` is supplied, `lms unload <model>` is called."""
    fake = MagicMock(returncode=0, stdout="", stderr="")
    with patch("ytagent.tools.vram.subprocess.run", return_value=fake) as mock_run:
        unload_lm_studio_model(enabled=True, timeout_s=10.0, model="gemma-4")
        args, _ = mock_run.call_args
        assert args[0] == ["lms", "unload", "gemma-4"]


def test_no_model_uses_unload_all():
    """When `model` is None, `lms unload --all` is called."""
    fake = MagicMock(returncode=0, stdout="", stderr="")
    with patch("ytagent.tools.vram.subprocess.run", return_value=fake) as mock_run:
        unload_lm_studio_model(enabled=True, timeout_s=10.0, model=None)
        args, _ = mock_run.call_args
        assert args[0] == ["lms", "unload", "--all"]
