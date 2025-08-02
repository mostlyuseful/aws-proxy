import os
from pathlib import Path
import yaml

CONFIG_DIR = Path.home() / ".aws-proxy"
CONFIG_PATH = CONFIG_DIR / "config.yaml"

class Config:
    def __init__(self, default_region=None, default_key=None):
        self.default_region = default_region
        self.default_key = default_key

def load():
    """Load config from ~/.aws-proxy/config.yaml"""
    if not CONFIG_PATH.exists():
        return Config(default_region="us-east-1", default_key=None)
    with open(CONFIG_PATH, "r") as f:
        data = yaml.safe_load(f) or {}
    return Config(
        default_region=data.get("default_region", "us-east-1"),
        default_key=data.get("default_key")
    )

def save(cfg):
    """Save config to ~/.aws-proxy/config.yaml"""
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    with open(CONFIG_PATH, "w") as f:
        yaml.dump({
            "default_region": cfg.default_region,
            "default_key": cfg.default_key
        }, f)

def validate_key_path(key_path):
    """Validate that the SSH key path exists."""
    if not Path(key_path).expanduser().exists():
        raise FileNotFoundError(f"SSH key not found: {key_path}")