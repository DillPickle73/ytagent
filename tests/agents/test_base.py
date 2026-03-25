import os
import json
import pytest
from pathlib import Path
from unittest.mock import MagicMock, patch
from ytagent.agents.base import BaseAgent


class AgentUnderTest(BaseAgent):
    """Concrete subclass of BaseAgent used for testing."""
    name = "test_agent"
    fixture_file = "base_fixture.json"


@pytest.fixture(autouse=True)
def clean_env(monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    # Reset class-level sink registry between tests to prevent bleed
    if hasattr(BaseAgent, "_log_sinks"):
        BaseAgent._log_sinks = {}


@pytest.fixture
def agent(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    return AgentUnderTest(channel_id="test-ch")


def test_mock_mode_no_api_key(agent):
    assert agent._mock is True


def test_mock_call_returns_fixture(agent):
    result = agent.call([{"role": "user", "content": "hi"}])
    assert "content" in result
    assert isinstance(result["content"], str)


def test_mock_call_has_usage(agent):
    result = agent.call([{"role": "user", "content": "hi"}])
    assert "usage" in result
    assert "input_tokens" in result["usage"]
    assert "output_tokens" in result["usage"]


def test_channel_id_stored():
    agent = AgentUnderTest(channel_id="ch1")
    assert agent.channel_id == "ch1"


def test_log_dir_created(agent, tmp_path):
    # Agent init creates the log directory under the chdir'd tmp_path
    log_dir = tmp_path / "data" / "test-ch" / "logs"
    assert log_dir.is_dir()


def test_retry_logic(monkeypatch, tmp_path):
    """Verify retry on transient errors: RateLimitError raised twice, succeeds on 3rd."""
    monkeypatch.setenv("ANTHROPIC_API_KEY", "fake-key")
    monkeypatch.chdir(tmp_path)
    from anthropic import RateLimitError
    import httpx

    agent = AgentUnderTest(channel_id="retry-test")
    assert agent._mock is False

    mock_response = MagicMock()
    mock_response.content = [MagicMock(text="success")]
    mock_response.usage.input_tokens = 10
    mock_response.usage.output_tokens = 5

    call_count = 0

    def fake_create(**kwargs):
        nonlocal call_count
        call_count += 1
        if call_count < 3:
            http_response = httpx.Response(
                429, request=httpx.Request("POST", "https://api.anthropic.com")
            )
            raise RateLimitError(
                message="rate limit exceeded",
                response=http_response,
                body={"error": {"message": "rate limit exceeded"}},
            )
        return mock_response

    agent._client = MagicMock()
    agent._client.messages.create = fake_create

    with patch("ytagent.agents.base.time.sleep"):
        result = agent.call([{"role": "user", "content": "test"}])

    assert call_count == 3
    assert result["content"] == "success"


def test_cost_log(tmp_path, monkeypatch):
    """After _append_cost_log, api_costs.json exists with a cost_usd entry (INFRA-09)."""
    monkeypatch.chdir(tmp_path)
    agent = AgentUnderTest(channel_id="cost-test")
    agent._append_cost_log(input_tokens=100, output_tokens=50, cost=0.0009)

    costs_path = tmp_path / "data" / "cost-test" / "logs" / "api_costs.json"
    assert costs_path.exists()

    data = json.loads(costs_path.read_text())
    assert len(data) == 1
    assert "cost_usd" in data[0]
    assert data[0]["cost_usd"] == 0.0009
    assert data[0]["agent"] == "test_agent"
    assert data[0]["channel_id"] == "cost-test"
