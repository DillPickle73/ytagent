from ytagent.__main__ import run_startup_checks


def test_version_check_passes():
    """Current Python passes the version check (we ARE running >=3.10, <3.13)."""
    result = run_startup_checks()
    assert result is True
