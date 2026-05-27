from ytagent.validation import (
    validate_script,
    validate_seo,
    validate_production,
    ERROR_VALIDATION,
    ERROR_TOOL,
)
from tests.agents.test_script import VALID_SCRIPT
from tests.test_schemas import VALID_SEO


def test_validate_script_ok():
    assert validate_script(VALID_SCRIPT).ok


def test_validate_script_bad_returns_validation_kind():
    r = validate_script({**VALID_SCRIPT, "lines": []})
    assert not r.ok and r.error_kind == ERROR_VALIDATION


def test_validate_seo_ok():
    assert validate_seo(VALID_SEO).ok


def test_validate_production_missing(tmp_path):
    r = validate_production(tmp_path / "nope.mp4")
    assert not r.ok and r.error_kind == ERROR_TOOL


def test_validate_production_ok(tmp_path):
    f = tmp_path / "v.mp4"
    f.write_bytes(b"\x00" * 2048)
    assert validate_production(f).ok
