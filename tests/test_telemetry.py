"""Tests for ytagent/telemetry.py — Phoenix bootstrap, never blocks pipeline."""
import sys
from unittest.mock import MagicMock


def test_init_tracing_disabled_returns_false():
    from ytagent.telemetry import init_tracing
    assert init_tracing(enabled=False) is False


def test_init_tracing_enabled_with_mocked_deps(monkeypatch):
    """Enabled + deps available: launches Phoenix and instruments OpenAI SDK."""
    fake_phoenix = MagicMock()
    fake_instrumentor = MagicMock()
    fake_oi = MagicMock(OpenAIInstrumentor=MagicMock(return_value=fake_instrumentor))

    monkeypatch.setitem(sys.modules, "phoenix", fake_phoenix)
    monkeypatch.setitem(sys.modules, "openinference.instrumentation.openai", fake_oi)

    from ytagent.telemetry import init_tracing
    assert init_tracing(enabled=True) is True
    fake_phoenix.launch_app.assert_called_once()
    fake_instrumentor.instrument.assert_called_once()


def test_init_tracing_swallows_failure(monkeypatch):
    """If Phoenix boot raises (e.g. port in use), return False; do not propagate."""
    fake_phoenix = MagicMock()
    fake_phoenix.launch_app.side_effect = RuntimeError("port 6006 in use")
    fake_oi = MagicMock()
    monkeypatch.setitem(sys.modules, "phoenix", fake_phoenix)
    monkeypatch.setitem(sys.modules, "openinference.instrumentation.openai", fake_oi)

    from ytagent.telemetry import init_tracing
    assert init_tracing(enabled=True) is False
