import json
import os
import tomllib
from dataclasses import dataclass
from pathlib import Path


@dataclass
class Config:
    model: str = "deepseek-v4-flash"
    max_retries: int = 3
    llm_timeout: float = 30.0
    auto_approve: bool = False
    verbose: bool = False
    base_url: str | None = None


def get_config_dir() -> Path:
    return Path.home() / ".ficsit"


def load_config(config_dir: Path | None = None) -> Config:
    if config_dir is None:
        config_dir = get_config_dir()
    config = Config()
    toml_path = config_dir / "config.toml"
    if toml_path.exists():
        with open(toml_path, "rb") as f:
            data = tomllib.load(f)
        if "model" in data:
            config.model = data["model"]
        if "max_retries" in data:
            config.max_retries = data["max_retries"]
        if "llm_timeout" in data:
            config.llm_timeout = data["llm_timeout"]
        if "auto_approve" in data:
            config.auto_approve = data["auto_approve"]
        if "verbose" in data:
            config.verbose = data["verbose"]
        if "base_url" in data:
            config.base_url = data["base_url"]
    # Fallback to environment variable
    if not config.base_url:
        config.base_url = os.environ.get("OPENAI_BASE_URL")
    return config


def save_config(config: Config, config_dir: Path | None = None):
    if config_dir is None:
        config_dir = get_config_dir()
    config_dir.mkdir(parents=True, exist_ok=True)
    toml_path = config_dir / "config.toml"
    lines = [
        f"model = {json.dumps(config.model)}",
        f"max_retries = {config.max_retries}",
        f"llm_timeout = {config.llm_timeout}",
        f"auto_approve = {str(config.auto_approve).lower()}",
        f"verbose = {str(config.verbose).lower()}",
    ]
    if config.base_url:
        lines.append(f"base_url = {json.dumps(config.base_url)}")
    toml_path.write_text("\n".join(lines) + "\n")
