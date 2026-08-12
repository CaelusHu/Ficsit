import tempfile
from pathlib import Path

from ficsit.config import Config, load_config, save_config


def test_config_defaults():
    config = Config()
    assert config.model == "deepseek-v4-flash"
    assert config.max_retries == 3
    assert config.llm_timeout == 30.0


def test_load_config_with_toml():
    content = """
model = "gpt-4o-mini"
max_retries = 5
llm_timeout = 12.5
"""
    with tempfile.TemporaryDirectory() as tmp:
        config_dir = Path(tmp) / ".ficsit"
        config_dir.mkdir()
        toml_path = config_dir / "config.toml"
        toml_path.write_text(content)
        config = load_config(config_dir)
        assert config.model == "gpt-4o-mini"
        assert config.max_retries == 5
        assert config.llm_timeout == 12.5


def test_load_config_missing_file():
    with tempfile.TemporaryDirectory() as tmp:
        config_dir = Path(tmp) / ".ficsit"
        config_dir.mkdir()
        config = load_config(config_dir)
        assert config.model == "deepseek-v4-flash"
        assert config.max_retries == 3
        assert config.llm_timeout == 30.0


def test_save_and_load_base_url():
    with tempfile.TemporaryDirectory() as tmp:
        config_dir = Path(tmp) / ".ficsit"
        config = Config(model="deepseek-v4-flash", base_url="https://proxy.example/v1")
        save_config(config, config_dir)

        loaded = load_config(config_dir)
        assert loaded.model == "deepseek-v4-flash"
        assert loaded.base_url == "https://proxy.example/v1"
