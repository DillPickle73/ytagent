import pytest
from pathlib import Path
from ytagent.db.schema import init_db


@pytest.fixture(autouse=True)
def set_mock_mode(monkeypatch):
    """Ensure all tests run in mock mode by default."""
    monkeypatch.setenv("YTAGENT_MOCK", "1")


@pytest.fixture
def channel_id():
    return "test-channel"


@pytest.fixture
def tmp_data_dir(tmp_path):
    return tmp_path / "data"


@pytest.fixture
def conn():
    return init_db(":memory:")


@pytest.fixture
def gpu_memory_baseline():
    """Yield a snapshot of allocated CUDA VRAM before/after a test body.

    Returns an object with `.before` and `.after` (bytes). Sets `.delta_mb`
    after the yield. If torch/CUDA is unavailable, all fields stay 0 and
    tests can still assert `delta_mb < 50`.
    """
    class _Baseline:
        before: int = 0
        after: int = 0
        delta_mb: float = 0.0

    b = _Baseline()
    try:
        import torch
        if torch.cuda.is_available():
            torch.cuda.empty_cache()
            b.before = torch.cuda.memory_allocated()
    except ImportError:
        pass
    yield b
    try:
        import torch
        if torch.cuda.is_available():
            torch.cuda.empty_cache()
            b.after = torch.cuda.memory_allocated()
            b.delta_mb = (b.after - b.before) / (1024 * 1024)
    except ImportError:
        pass
