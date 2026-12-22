"""Interactive first-run setup for OpenAI-compatible providers."""

import getpass
import os
import shutil
import sys
import tempfile
import warnings
from contextlib import redirect_stdout
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit

from dotenv import set_key

from ficsit.config import Config, save_config


@dataclass(frozen=True)
class Provider:
    name: str
    model: str
    base_url: str
    aliases: tuple[str, ...]


PROVIDERS = (
    Provider("OpenAI", "gpt-4.1-mini", "https://api.openai.com/v1", ("openai",)),
    Provider(
        "Google Gemini",
        "gemini-4-hydrogen",
        "https://generativelanguage.googleapis.com/v1beta/openai/",
        ("google", "gemini", "google gemini"),
    ),
    Provider(
        "DeepSeek",
        "deepseek-v4-flash",
        "https://api.deepseek.com",
        ("deepseek", "dpsk"),
    ),
    Provider(
        "Qwen（百炼·北京）",
        "qwen-plus",
        "https://dashscope.aliyuncs.com/compatible-mode/v1",
        ("qwen", "通义千问", "千问"),
    ),
)


def normalize_key(value: str | None) -> str:
    """Treat the sample .env placeholder as unconfigured."""
    key = (value or "").strip()
    return "" if key == "your-key-here" else key


def _custom_provider() -> Provider:
    while True:
        endpoint = input("Base URL（例如 https://host.example/v1）：").strip()
        try:
            url = urlsplit(endpoint)
            if (
                url.scheme in {"https", "http"}
                and url.hostname
                and url.port != 0
                and url.username is None
                and not url.query
                and not url.fragment
                and not any(char.isspace() for char in endpoint)
            ):
                break
        except ValueError:
            pass
        print("请输入完整的 HTTP(S) 接口地址，密钥将在下一步单独输入。")
    while not (model := input("模型名称：").strip()):
        print("模型名称不能为空。")
    return Provider("自定义", model, endpoint, ())


def _choose_provider() -> Provider:
    print("Ficsit · 首次配置\n尚未配置 API Key，请选择服务商。\n")
    for number, provider in enumerate(PROVIDERS, 1):
        print(f"  {number}. {provider.name}  ·  {provider.model}")
    print(f"  {len(PROVIDERS) + 1}. 自定义（其他地域或 OpenAI 兼容服务）")
    while True:
        choice = input("\n输入编号或服务商名称（Ctrl+C 取消）：").strip().casefold()
        for number, provider in enumerate(PROVIDERS, 1):
            if choice == str(number) or choice in provider.aliases:
                return provider
        if choice in {str(len(PROVIDERS) + 1), "custom", "自定义"}:
            return _custom_provider()
        print("未识别该选项，请重新选择。")


def _save_setup(config_dir: Path, config: Config, key: str) -> None:
    config_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
    settings = config_dir / "config.toml"
    credentials = config_dir / ".env"
    # Prepare both files before publishing either. Keep unrelated .env entries.
    with tempfile.TemporaryDirectory(dir=config_dir) as temp:
        staging = Path(temp)
        new_env = staging / ".env"
        previous = staging / "previous.toml"
        if settings.exists():
            shutil.copy2(settings, previous)
        if credentials.exists():
            shutil.copyfile(credentials, new_env)
        save_config(config, staging)
        set_key(new_env, "OPENAI_API_KEY", key)
        new_env.chmod(0o600)
        os.replace(staging / "config.toml", settings)
        try:
            os.replace(new_env, credentials)
        except OSError:
            if previous.exists():
                os.replace(previous, settings)
            else:
                settings.unlink()
            raise


def setup_connection(
    config_dir: Path,
    config: Config,
    *,
    base_url: str | None = None,
    model: str | None = None,
) -> str:
    if not sys.stdin.isatty():
        sys.exit(
            "Missing API key. Run 'ficsit' in an interactive terminal to set it up."
        )

    with redirect_stdout(sys.stderr):
        try:
            provider = _choose_provider()
            config.base_url = provider.base_url
            config.model = provider.model
            print(f"已选择 {provider.name} · {config.model} · {config.base_url}")
            if base_url or model:
                print(
                    f"本次启动使用 {model or config.model} · {base_url or config.base_url}"
                )
            with warnings.catch_warnings():
                warnings.simplefilter("error", getpass.GetPassWarning)
                while not (
                    key := normalize_key(getpass.getpass("API Key（输入隐藏）："))
                ):
                    print("请填写实际的 API Key，不能留空或使用示例值。")
            _save_setup(config_dir, config, key)
        except (KeyboardInterrupt, EOFError):
            sys.exit("\n已取消配置。")
        except getpass.GetPassWarning:
            sys.exit("当前终端无法隐藏输入，请在交互式终端中重试。")
        except OSError:
            sys.exit(f"无法保存配置，请检查 {config_dir} 的写入权限。")
        print(f"配置已保存到 {config_dir}。\n")
    return key
