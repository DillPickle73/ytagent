import pytest
from pathlib import Path


@pytest.fixture
def channel_id():
    return "test-channel"


@pytest.fixture
def tmp_data_dir(tmp_path):
    return tmp_path / "data"
