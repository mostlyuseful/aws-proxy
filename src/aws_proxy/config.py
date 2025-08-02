import os
from pathlib import Path
import yaml
from platformdirs import user_config_dir

CONFIG_DIR = Path(user_config_dir("aws-proxy"))
CONFIG_PATH = CONFIG_DIR / "config.yaml"


class Config:
    def __init__(
        self, default_region=None, default_key_name=None, default_key_path=None
    ):
        self.default_region = default_region
        self.default_key_name = default_key_name
        self.default_key_path = default_key_path


def load() -> Config:
    """Load config from ~/.aws-proxy/config.yaml"""
    if not CONFIG_PATH.exists():
        return Config(
            default_region="us-east-1", default_key_name=None, default_key_path=None
        )
    with open(CONFIG_PATH, "r") as f:
        data = yaml.safe_load(f) or {}
    return Config(
        default_region=data.get("default_region", "us-east-1"),
        default_key_name=data.get("default_key_name"),
        default_key_path=data.get("default_key_path"),
    )


def save(cfg):
    """Save config to ~/.aws-proxy/config.yaml"""
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    with open(CONFIG_PATH, "w") as f:
        yaml.dump(
            {
                "default_region": cfg.default_region,
                "default_key_name": cfg.default_key_name,
                "default_key_path": cfg.default_key_path,
            },
            f,
        )


def validate_key_path(key_path):
    """Validate that the SSH key path exists."""
    if not Path(key_path).expanduser().exists():
        raise FileNotFoundError(f"SSH key not found: {key_path}")
