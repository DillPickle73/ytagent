"""Integration tests for Phase 9 VRAM handoff — orchestrator + unload stub."""
from unittest.mock import patch, MagicMock

import pytest

from ytagent.config.models import AppConfig
from ytagent.db.state_machine import PipelineState, advance_state, create_video
from ytagent.orchestrator import Orchestrator


@pytest.fixture
def staged_video(conn):
    """Return (orchestrator, video_id) with the video already at SEO_DONE."""
    vid = create_video(conn, "test-channel", "phase9-handoff")
    advance_state(conn, vid, PipelineState.SCRIPTED)
    advance_state(conn, vid, PipelineState.SEO_DONE)
    return Orchestrator(conn=conn, config=AppConfig()), vid


def test_unload_called_once_before_production(staged_video, monkeypatch):
    orch, vid = staged_video
    calls: list[dict] = []

    # These tests exercise VRAM-unload wiring with MagicMock agents that write no
    # artifacts; the Weeks 3-4 validation gate is orthogonal here, so neutralize it.
    monkeypatch.setattr(Orchestrator, "_run_validation_gate", lambda self, *a, **k: None)

    def fake_unload(*, enabled, timeout_s, model=None):
        calls.append({"enabled": enabled, "timeout_s": timeout_s, "model": model})
        return True

    monkeypatch.setattr(
        "ytagent.orchestrator.unload_llm", fake_unload
    )
    # Stub production so we exercise wiring without touching GPU/filesystem.
    with patch("ytagent.orchestrator.ProductionAgent") as MockProd:
        MockProd.return_value.produce = MagicMock(return_value=None)
        orch.process_video(vid)

    assert len(calls) == 1
    assert calls[0]["enabled"] is True
    assert calls[0]["model"] == AppConfig().agents.llm_model
    MockProd.assert_called_once()


def test_unload_failure_does_not_stop_pipeline(staged_video, monkeypatch):
    """VRAM-03: if unload returns False, pipeline still proceeds."""
    orch, vid = staged_video
    monkeypatch.setattr(Orchestrator, "_run_validation_gate", lambda self, *a, **k: None)
    monkeypatch.setattr(
        "ytagent.orchestrator.unload_llm",
        lambda **kw: False,
    )
    with patch("ytagent.orchestrator.ProductionAgent") as MockProd:
        MockProd.return_value.produce = MagicMock(return_value=None)
        final = orch.process_video(vid)

    assert final == PipelineState.PENDING_APPROVAL
    MockProd.assert_called_once()


def test_unload_skipped_when_not_at_production_boundary(conn, monkeypatch):
    """Unload must NOT fire for the script or seo stages."""
    vid = create_video(conn, "test-channel", "phase9-noboundary")
    calls: list = []
    monkeypatch.setattr(Orchestrator, "_run_validation_gate", lambda self, *a, **k: None)
    monkeypatch.setattr(
        "ytagent.orchestrator.unload_llm",
        lambda **kw: calls.append(kw) or True,
    )
    orch = Orchestrator(conn=conn, config=AppConfig())
    # Stub all three agents so we exercise the full stage walk.
    with patch("ytagent.orchestrator.ScriptAgent") as MockScript, \
         patch("ytagent.orchestrator.SeoThumbnailAgent") as MockSeo, \
         patch("ytagent.orchestrator.ProductionAgent") as MockProd:
        MockScript.return_value.generate = MagicMock()
        MockSeo.return_value.generate_metadata = MagicMock()
        MockProd.return_value.produce = MagicMock()
        orch.process_video(vid)

    # Exactly one unload call — at the SEO_DONE → PRODUCED boundary.
    assert len(calls) == 1
