import tempfile
from pathlib import Path

from ficsit.config import Config, load_config


def test_config_defaults():
    config = Config()
    assert config.model == "gpt-4o"
    assert config.max_retries == 3
    assert config.project_root == "."


def test_load_config_with_toml():
    content = """
model = "gpt-4o-mini"
max_retries = 5
"""
    with tempfile.TemporaryDirectory() as tmp:
        config_dir = Path(tmp) / ".ficsit"
        config_dir.mkdir()
        toml_path = config_dir / "config.toml"
        toml_path.write_text(content)
        config = load_config(config_dir)
        assert config.model == "gpt-4o-mini"
        assert config.max_retries == 5
        assert config.project_root == "."


def test_load_config_missing_file():
    with tempfile.TemporaryDirectory() as tmp:
        config_dir = Path(tmp) / ".ficsit"
        config_dir.mkdir()
        config = load_config(config_dir)
        assert config.model == "gpt-4o"
        assert config.max_retries == 3
