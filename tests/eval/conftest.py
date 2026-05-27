import os
import pytest
import httpx
from ytagent.config.loader import load_config


@pytest.fixture(scope="session")
def live_config():
    return load_config()


@pytest.fixture(scope="session", autouse=True)
def _require_local_llm(live_config):
    """Eval cases call the real generator. Skip the suite if LM Studio is down."""
    url = live_config.agents.llm_url.rstrip("/") + "/models"
    try:
        httpx.get(url, timeout=2.0)
    except Exception:
        pytest.skip(f"local LLM not reachable at {url}; eval suite skipped")


@pytest.fixture(autouse=True)
def _real_mode(monkeypatch):
    """Eval runs the real LLM, not fixtures."""
    monkeypatch.delenv("YTAGENT_MOCK", raising=False)
