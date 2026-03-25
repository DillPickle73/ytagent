import pytest
from pathlib import Path
from ytagent.db.schema import init_db


@pytest.fixture
def channel_id():
    return "test-channel"


@pytest.fixture
def tmp_data_dir(tmp_path):
    return tmp_path / "data"


@pytest.fixture
def conn():
    return init_db(":memory:")
