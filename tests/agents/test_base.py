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
    monkeypatch.setenv("YTAGENT_MOCK", "1")
    if hasattr(BaseAgent, "_log_sinks"):
        BaseAgent._log_sinks = {}


@pytest.fixture
def agent(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    return AgentUnderTest(channel_id="test-ch")


def test_mock_mode_default(agent):
    """Mock mode is active when YTAGENT_MOCK=1 is set."""
    assert agent._mock is True


def test_mock_mode_env_var(tmp_path, monkeypatch):
    """LLM-04: YTAGENT_MOCK=1 triggers mock mode."""
    monkeypatch.setenv("YTAGENT_MOCK", "1")
    monkeypatch.chdir(tmp_path)
    agent = AgentUnderTest(channel_id="mock-test")
    assert agent._mock is True
    assert agent._client is None


def test_client_uses_llm_url(tmp_path, monkeypatch):
    """LLM-01: BaseAgent creates OpenAI client with the configured LLM URL."""
    monkeypatch.delenv("YTAGENT_MOCK", raising=False)
    monkeypatch.chdir(tmp_path)
    from ytagent.config.models import AppConfig
    config = AppConfig()
    agent = AgentUnderTest(channel_id="url-test", config=config)
    assert agent._mock is False
    assert agent._client is not None
    assert agent._client.base_url.host == "localhost"
    assert agent._client.base_url.port == 8080
    assert agent.model == "gemma-4"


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
    log_dir = tmp_path / "data" / "test-ch" / "logs"
    assert log_dir.is_dir()


def test_retry_logic(monkeypatch, tmp_path):
    """LLM-05: Retry on transient OpenAI SDK errors."""
    monkeypatch.delenv("YTAGENT_MOCK", raising=False)
    monkeypatch.chdir(tmp_path)
    from openai import RateLimitError
    import httpx

    agent = AgentUnderTest(channel_id="retry-test")
    assert agent._mock is False

    mock_response = MagicMock()
    mock_response.choices = [MagicMock()]
    mock_response.choices[0].message.content = "success"
    mock_response.usage.prompt_tokens = 10
    mock_response.usage.completion_tokens = 5

    call_count = 0

    def fake_create(**kwargs):
        nonlocal call_count
        call_count += 1
        if call_count < 3:
            http_response = httpx.Response(
                429, request=httpx.Request("POST", "http://localhost:1234/v1")
            )
            raise RateLimitError(
                message="rate limit exceeded",
                response=http_response,
                body={"error": {"message": "rate limit exceeded"}},
            )
        return mock_response

    agent._client = MagicMock()
    agent._client.chat.completions.create = fake_create

    with patch("ytagent.agents.base.time.sleep"):
        result = agent.call([{"role": "user", "content": "test"}])

    assert call_count == 3
    assert result["content"] == "success"


def test_empty_content_raises(tmp_path, monkeypatch):
    """llama-server returns empty content when Gemma's reasoning consumes the
    token budget. base.py must raise, not pass '' to the JSON parser downstream.
    """
    monkeypatch.delenv("YTAGENT_MOCK", raising=False)
    monkeypatch.chdir(tmp_path)
    agent = AgentUnderTest(channel_id="empty-test")
    assert agent._mock is False

    mock_response = MagicMock()
    mock_response.choices = [MagicMock()]
    mock_response.choices[0].message.content = ""
    mock_response.usage.prompt_tokens = 20
    mock_response.usage.completion_tokens = 64

    agent._client = MagicMock()
    agent._client.chat.completions.create = MagicMock(return_value=mock_response)

    with pytest.raises(ValueError, match="empty content"):
        agent.call([{"role": "user", "content": "hi"}], max_tokens=64)


def test_cost_log(tmp_path, monkeypatch):
    """LLM-06: Cost log has token counts, no cost_usd field."""
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("YTAGENT_MOCK", "1")
    agent = AgentUnderTest(channel_id="cost-test")
    agent._append_cost_log(input_tokens=100, output_tokens=50)

    costs_path = tmp_path / "data" / "cost-test" / "logs" / "api_costs.json"
    assert costs_path.exists()

    data = json.loads(costs_path.read_text())
    assert len(data) == 1
    assert data[0]["input_tokens"] == 100
    assert data[0]["output_tokens"] == 50
    assert "cost_usd" not in data[0]
    assert data[0]["agent"] == "test_agent"
    assert data[0]["channel_id"] == "cost-test"
