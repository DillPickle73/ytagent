from ytagent.config.models import AgentsConfig


def test_agents_config_has_unload_defaults():
    c = AgentsConfig()
    assert c.lm_studio_unload_enabled is True
    assert c.lm_studio_unload_timeout_s == 10.0


def test_agents_config_accepts_unload_overrides():
    c = AgentsConfig(lm_studio_unload_enabled=False, lm_studio_unload_timeout_s=5.5)
    assert c.lm_studio_unload_enabled is False
    assert c.lm_studio_unload_timeout_s == 5.5
