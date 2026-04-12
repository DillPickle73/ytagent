import pytest
import yaml
from pydantic import ValidationError


def test_load_config_defaults(tmp_path, monkeypatch):
    """Empty YAML -> all defaults."""
    monkeypatch.chdir(tmp_path)
    (tmp_path / "config.yaml").write_text("{}")
    import ytagent.config.loader as loader
    loader._config = None
    config = loader.load_config(str(tmp_path / "config.yaml"))
    assert config.pipeline.max_retries == 2
    assert config.default_channel_id == "default"
    assert config.agents.lm_studio_url == "http://localhost:1234/v1"
    assert config.agents.lm_studio_model == "gemma-4"
    assert not hasattr(config.agents, "default_model")
    assert not hasattr(config.agents, "script_model")


def test_load_config_override(tmp_path, monkeypatch):
    """Custom YAML overrides defaults."""
    monkeypatch.chdir(tmp_path)
    data = {
        "pipeline": {"max_retries": 5},
        "default_channel_id": "my-channel",
        "agents": {"lm_studio_model": "llama-3"},
    }
    (tmp_path / "config.yaml").write_text(yaml.dump(data))
    import ytagent.config.loader as loader
    loader._config = None
    config = loader.load_config(str(tmp_path / "config.yaml"))
    assert config.pipeline.max_retries == 5
    assert config.default_channel_id == "my-channel"
    assert config.agents.lm_studio_model == "llama-3"


def test_load_config_invalid_type(tmp_path, monkeypatch):
    """Invalid type raises ValidationError."""
    monkeypatch.chdir(tmp_path)
    data = {"pipeline": {"max_retries": "not_a_number"}}
    (tmp_path / "config.yaml").write_text(yaml.dump(data))
    import ytagent.config.loader as loader
    loader._config = None
    with pytest.raises(ValidationError):
        loader.load_config(str(tmp_path / "config.yaml"))


def test_get_config_before_load_raises():
    """get_config() before load raises RuntimeError."""
    import ytagent.config.loader as loader
    loader._config = None
    with pytest.raises(RuntimeError, match="Config not loaded"):
        loader.get_config()
