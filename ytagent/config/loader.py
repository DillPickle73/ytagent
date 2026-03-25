import yaml
from pathlib import Path
from dotenv import load_dotenv
from .models import AppConfig

_config: AppConfig | None = None


def load_config(config_path: str = "config.yaml") -> AppConfig:
    global _config
    load_dotenv()
    path = Path(config_path)
    data = {}
    if path.exists():
        with open(path) as f:
            data = yaml.safe_load(f) or {}
    _config = AppConfig(**data)
    return _config


def get_config() -> AppConfig:
    if _config is None:
        raise RuntimeError("Config not loaded. Call load_config() first.")
    return _config
