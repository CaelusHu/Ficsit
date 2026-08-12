import argparse
import getpass
import os
import sys
from collections.abc import Callable
from pathlib import Path

from dotenv import load_dotenv, set_key

from ficsit import __version__
from ficsit.classifier import FailureClassifier
from ficsit.config import Config, get_config_dir, load_config, save_config
from ficsit.controller import Controller
from ficsit.guardian import Guardian
from ficsit.llm.openai_client import OpenAIClient
from ficsit.repl import REPL
from ficsit.tools import (
    DeleteFileTool,
    GrepCodeTool,
    ListDirTool,
    ReadFileTool,
    ReadLinesTool,
    RunShellTool,
    RunTestTool,
    SearchFilesTool,
    WriteFileTool,
)
from ficsit.tools.registry import ToolRegistry
from ficsit.validators.lint_validator import LintValidator
from ficsit.validators.test_validator import TestValidator


def ensure_api_key(config_dir: Path) -> str:
    """Check for API key in project .env or user config .env, prompt user if missing."""
    project_env = Path(".env")
    user_env = config_dir / ".env"

    for env_path in [project_env, user_env]:
        if env_path.exists():
            load_dotenv(env_path)

    api_key = os.environ.get("OPENAI_API_KEY", "")
    if not api_key:
        print("OpenAI API Key not found.")
        api_key = getpass.getpass("Enter your OpenAI API Key: ").strip()
        if not api_key:
            print("API Key is required.")
            sys.exit(1)
        config_dir.mkdir(parents=True, exist_ok=True)
        set_key(str(user_env), "OPENAI_API_KEY", api_key)
        print(f"API Key saved to {user_env}")
        project_gitignore = Path(".gitignore")
        if not project_gitignore.exists():
            project_gitignore.write_text(".env\n")
        else:
            content = project_gitignore.read_text()
            if ".env" not in content:
                project_gitignore.write_text(content + "\n.env\n")
    return api_key


def ensure_base_url(config_dir: Path, config: Config) -> Config:
    """Prompt for an OpenAI-compatible proxy URL when one is not configured."""
    if config.base_url or not sys.stdin.isatty():
        return config

    base_url = input("OpenAI-compatible base URL (blank for default OpenAI): ").strip()
    if base_url:
        config.base_url = base_url
        save_config(config, config_dir)
        print(f"Base URL saved to {config_dir / 'config.toml'}")
    return config


def test_connection(config_dir: Path) -> bool:
    config = load_config(config_dir)
    api_key = ensure_api_key(config_dir)
    llm = OpenAIClient(
        api_key=api_key,
        model=config.model,
        base_url=config.base_url,
        timeout=config.llm_timeout,
    )
    result = llm.chat([{"role": "user", "content": "Say hello in one sentence."}])
    content = (result.content or "").strip()
    print("Connection OK.")
    if content:
        print(f"Model reply: {content}")
    return True


def build_controller(
    config: Config,
    api_key: str,
    user_confirm: Callable[[str], bool] | None = None,
) -> Controller:
    workspace_root = Path.cwd().resolve()
    llm = OpenAIClient(
        api_key=api_key,
        model=config.model,
        base_url=config.base_url,
        timeout=config.llm_timeout,
    )

    registry = ToolRegistry()
    for tool_cls in [
        ReadFileTool,
        WriteFileTool,
        DeleteFileTool,
        RunShellTool,
        RunTestTool,
        ListDirTool,
        SearchFilesTool,
        GrepCodeTool,
        ReadLinesTool,
    ]:
        registry.register(tool_cls(workspace_root))

    guardian = Guardian(project_root=str(workspace_root))
    validators = [TestValidator(), LintValidator()]
    classifier = FailureClassifier()

    return Controller(
        llm=llm,
        registry=registry,
        guardian=guardian,
        validators=validators,
        classifier=classifier,
        max_retries=config.max_retries,
        verbose=config.verbose,
        user_confirm=user_confirm,
    )


def main():
    parser = argparse.ArgumentParser(description="Ficsit — Coding Agent Harness")
    parser.add_argument("--version", action="version", version=f"Ficsit {__version__}")
    parser.add_argument(
        "--verbose", "-v", action="store_true", help="Enable verbose output"
    )
    parser.add_argument("--model", type=str, default=None, help="OpenAI model to use")
    subparsers = parser.add_subparsers(dest="command")

    config_parser = subparsers.add_parser("config", help="Manage configuration")
    config_sub = config_parser.add_subparsers(dest="config_action")

    set_parser = config_sub.add_parser("set", help="Set a config value")
    set_parser.add_argument("key", type=str, help="Config key")
    set_parser.add_argument("value", type=str, nargs="?", help="Config value")

    show_parser = config_sub.add_parser("show", help="Show config value")
    show_parser.add_argument(
        "key", type=str, nargs="?", default="all", help="Config key"
    )

    delete_parser = config_sub.add_parser("delete", help="Delete a config value")
    delete_parser.add_argument("key", type=str, help="Config key")

    config_sub.add_parser("test", help="Test model connectivity")

    args = parser.parse_args()
    config_dir = get_config_dir()
    user_env = config_dir / ".env"

    if args.command == "config":
        config = load_config(config_dir)
        if args.config_action == "set":
            if args.key == "key":
                api_key = getpass.getpass("Enter your OpenAI API Key: ").strip()
                if not api_key:
                    print("API Key is required.")
                    return
                config_dir.mkdir(parents=True, exist_ok=True)
                set_key(str(user_env), "OPENAI_API_KEY", api_key)
                print("API Key set.")
            elif args.key in ("base_url", "base-url", "url"):
                value = args.value or input("OpenAI-compatible base URL: ").strip()
                if not value:
                    print("Base URL is required.")
                    return
                config.base_url = value
                save_config(config, config_dir)
                print("Base URL set.")
            elif args.key == "model":
                value = args.value or input("Model: ").strip()
                if not value:
                    print("Model is required.")
                    return
                config.model = value
                save_config(config, config_dir)
                print("Model set.")
            elif args.key in ("llm_timeout", "timeout"):
                value = args.value or input("LLM timeout in seconds: ").strip()
                try:
                    timeout = float(value)
                except ValueError:
                    print("Timeout must be a number.")
                    return
                if timeout <= 0:
                    print("Timeout must be greater than 0.")
                    return
                config.llm_timeout = timeout
                save_config(config, config_dir)
                print("LLM timeout set.")
            else:
                print(f"Unknown config key: {args.key}")
        elif args.config_action == "show":
            if args.key in ("all", "config"):
                if user_env.exists():
                    load_dotenv(user_env)
                key = os.environ.get("OPENAI_API_KEY", "")
                print(f"Model: {config.model}")
                print(f"Base URL: {config.base_url or '[default OpenAI]'}")
                print(f"LLM timeout: {config.llm_timeout}s")
                print("API Key: " + ("[set]" if key else "[not set]"))
            elif args.key == "key":
                if user_env.exists():
                    load_dotenv(user_env)
                key = os.environ.get("OPENAI_API_KEY", "")
                print("API Key: " + ("[set]" if key else "[not set]"))
            elif args.key in ("base_url", "base-url", "url"):
                print(f"Base URL: {config.base_url or '[default OpenAI]'}")
            elif args.key == "model":
                print(f"Model: {config.model}")
            elif args.key in ("llm_timeout", "timeout"):
                print(f"LLM timeout: {config.llm_timeout}s")
            else:
                print(f"Unknown config key: {args.key}")
        elif args.config_action == "delete":
            if args.key == "key":
                if user_env.exists():
                    content = user_env.read_text()
                    lines = [
                        l for l in content.splitlines() if "OPENAI_API_KEY" not in l
                    ]
                    user_env.write_text("\n".join(lines) + "\n")
                    if "OPENAI_API_KEY" in os.environ:
                        del os.environ["OPENAI_API_KEY"]
                    print("API Key deleted.")
            elif args.key in ("base_url", "base-url", "url"):
                config.base_url = None
                save_config(config, config_dir)
                if "OPENAI_BASE_URL" in os.environ:
                    del os.environ["OPENAI_BASE_URL"]
                print("Base URL deleted.")
            elif args.key == "model":
                config.model = Config().model
                save_config(config, config_dir)
                print(f"Model reset to {config.model}.")
            elif args.key in ("llm_timeout", "timeout"):
                config.llm_timeout = Config().llm_timeout
                save_config(config, config_dir)
                print(f"LLM timeout reset to {config.llm_timeout}s.")
            else:
                print(f"Unknown config key: {args.key}")
        elif args.config_action == "test":
            test_connection(config_dir)
        return

    config = load_config(config_dir)
    if args.verbose:
        config.verbose = True
    if args.model:
        config.model = args.model

    api_key = ensure_api_key(config_dir)
    config = ensure_base_url(config_dir, config)
    controller = build_controller(config, api_key)
    repl = REPL(controller, verbose=config.verbose)
    controller.states["execute"].user_confirm = repl._confirm
    repl.run()
