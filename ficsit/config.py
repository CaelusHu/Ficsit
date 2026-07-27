import tomllib
from dataclasses import dataclass
from pathlib import Path


@dataclass
class Config:
    model: str = "gpt-4o"
    max_retries: int = 3
    auto_approve: bool = False
    project_root: str = "."
    verbose: bool = False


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
        if "auto_approve" in data:
            config.auto_approve = data["auto_approve"]
        if "project_root" in data:
            config.project_root = data["project_root"]
        if "verbose" in data:
            config.verbose = data["verbose"]
    return config
