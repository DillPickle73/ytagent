import pytest
from pathlib import Path
from ytagent.db.schema import init_db


@pytest.fixture(autouse=True)
def set_mock_mode(monkeypatch):
    """Ensure all tests run in mock mode by default."""
    monkeypatch.setenv("YTAGENT_MOCK", "1")
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)


@pytest.fixture
def channel_id():
    return "test-channel"


@pytest.fixture
def tmp_data_dir(tmp_path):
    return tmp_path / "data"


@pytest.fixture
def conn():
    return init_db(":memory:")
