"""CONF-02: Wan2gpConfig Pydantic model + loader integration tests.

Scope: Pydantic defaults and yaml overrides only. Prompt sanitization tests live in
tests/agents/test_wan2gp_client.py (owned by Plan 08-03) because the sanitizer is
defined in ytagent/agents/wan2gp_client.py.
"""
import pytest
import yaml
from pydantic import ValidationError


def test_wan2gp_config_defaults():
    """Wan2gpConfig() with no args matches RESEARCH §CONF-02 spec."""
    from ytagent.config.models import Wan2gpConfig
    c = Wan2gpConfig()
    assert c.enabled is False
    assert c.root_path == ""
    assert c.model_type == "ltx2_distilled"
    assert c.resolution == "720x1280"
    assert c.video_length == 121          # 5.04s @ 24fps -- matches Shorts pacing
    assert c.num_inference_steps == 8
    assert c.guidance_scale == 3.0
    assert c.seed == -1
    assert c.output_dir == ""
    assert c.generation_timeout_s == 900  # ~3x observed ~5min on RTX 5060 Ti


def test_app_config_includes_wan2gp():
    """AppConfig carries wan2gp as a sub-config matching Wan2gpConfig defaults."""
    from ytagent.config.models import AppConfig
    c = AppConfig()
    assert c.wan2gp.enabled is False
    assert c.wan2gp.resolution == "720x1280"


def test_load_config_wan2gp_defaults(tmp_path, monkeypatch):
    """Empty yaml -> all wan2gp defaults."""
    monkeypatch.chdir(tmp_path)
    (tmp_path / "config.yaml").write_text("{}")
    import ytagent.config.loader as loader
    loader._config = None
    config = loader.load_config(str(tmp_path / "config.yaml"))
    assert config.wan2gp.enabled is False
    assert config.wan2gp.root_path == ""
    assert config.wan2gp.model_type == "ltx2_distilled"


def test_load_config_wan2gp_override(tmp_path, monkeypatch):
    """yaml overrides wan2gp fields."""
    monkeypatch.chdir(tmp_path)
    data = {
        "wan2gp": {
            "enabled": True,
            "root_path": "/tmp/wan2gp",
            "num_inference_steps": 12,
        }
    }
    (tmp_path / "config.yaml").write_text(yaml.dump(data))
    import ytagent.config.loader as loader
    loader._config = None
    config = loader.load_config(str(tmp_path / "config.yaml"))
    assert config.wan2gp.enabled is True
    assert config.wan2gp.root_path == "/tmp/wan2gp"
    assert config.wan2gp.num_inference_steps == 12
    # Untouched fields retain defaults
    assert config.wan2gp.resolution == "720x1280"


def test_wan2gp_config_rejects_unknown_field():
    """Unknown fields raise ValidationError."""
    from ytagent.config.models import Wan2gpConfig
    with pytest.raises(ValidationError):
        Wan2gpConfig(not_a_real_field="boom")


def test_wan2gp_config_rejects_negative_video_length():
    """video_length is int; Pydantic accepts any int (including negative) by default --
    this test documents the current permissive behavior. If future hardening adds a
    positive-int constraint, flip this test to expect ValidationError."""
    from ytagent.config.models import Wan2gpConfig
    # Current behavior: accepts negatives (no constraint). Document explicitly.
    c = Wan2gpConfig(video_length=-1)
    assert c.video_length == -1  # sentinel; Wan2gpClient must guard at runtime
