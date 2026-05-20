from ytagent.config.models import AgentsConfig


def test_agents_config_has_unload_defaults():
    c = AgentsConfig()
    assert c.llm_unload_enabled is True
    assert c.llm_unload_timeout_s == 10.0
    assert c.llm_port == 8080


def test_agents_config_accepts_unload_overrides():
    c = AgentsConfig(llm_unload_enabled=False, llm_unload_timeout_s=5.5, llm_port=9999)
    assert c.llm_unload_enabled is False
    assert c.llm_unload_timeout_s == 5.5
    assert c.llm_port == 9999
