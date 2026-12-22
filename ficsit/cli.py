import argparse
import getpass
import os
import sys
from collections.abc import Callable
from pathlib import Path

from dotenv import dotenv_values, set_key

from ficsit import __version__
from ficsit.classifier import FailureClassifier
from ficsit.config import Config, get_config_dir, load_config, save_config
from ficsit.controller import Controller
from ficsit.guardian import Guardian
from ficsit.llm.errors import LLMError
from ficsit.llm.openai_client import OpenAIClient
from ficsit.repl import REPL
from ficsit.setup import normalize_key, setup_connection
from ficsit.tools import default_registry
from ficsit.tools.registry import ToolRegistry
from ficsit.validators.lint_validator import LintValidator
from ficsit.validators.test_validator import TestValidator


def load_connection(config_dir: Path) -> tuple[Config, str]:
    """Resolve runtime settings without saving project overrides to user config."""
    config = load_config(config_dir)
    if key := normalize_key(os.environ.get("OPENAI_API_KEY")):
        return config, key

    project_env = Path(".env")
    if project_env.is_file():
        # A project endpoint must never receive a key inherited from the user.
        local = dotenv_values(project_env, interpolate=False)
        key = normalize_key(local.get("OPENAI_API_KEY"))
        if "${" in key:
            if resolved := normalize_key(
                dotenv_values(project_env).get("OPENAI_API_KEY")
            ):
                return config, resolved
        elif key:
            if endpoint := local.get("OPENAI_BASE_URL"):
                config.base_url = endpoint
            return config, key

    user_env = config_dir / ".env"
    key = dotenv_values(user_env).get("OPENAI_API_KEY") if user_env.is_file() else ""
    return config, normalize_key(key)


def prepare_connection(
    config_dir: Path, *, base_url: str | None = None, model: str | None = None
) -> tuple[Config, str]:
    config, key = load_connection(config_dir)
    if not key:
        key = setup_connection(config_dir, config, base_url=base_url, model=model)
    if model:
        config.model = model
    if base_url:
        config.base_url = base_url
    return ensure_base_url(config_dir, config), key


def ensure_base_url(config_dir: Path, config: Config) -> Config:
    """Use an explicitly configured endpoint for Qwen and DeepSeek."""
    if config.base_url:
        return config

    requires_url = config.model.lower().startswith(("qwen", "deepseek"))
    base_url = ""
    if sys.stdin.isatty():
        hint = "required" if requires_url else "blank for default OpenAI"
        base_url = input(f"OpenAI-compatible base URL ({hint}): ").strip()
    if base_url:
        config.base_url = base_url
        saved_config = load_config(config_dir)
        saved_config.base_url = base_url
        save_config(saved_config, config_dir)
        print(f"Base URL saved to {config_dir / 'config.toml'}")
    elif requires_url:
        sys.exit("Set your provider endpoint with 'ficsit config set base_url'.")
    return config


def test_connection(config_dir: Path) -> bool:
    config, api_key = prepare_connection(config_dir)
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
    *,
    registry: ToolRegistry | None = None,
) -> Controller:
    workspace_root = Path.cwd().resolve()
    llm = OpenAIClient(
        api_key=api_key,
        model=config.model,
        base_url=config.base_url,
        timeout=config.llm_timeout,
    )

    if registry is None:
        registry = default_registry(workspace_root)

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
    parser.add_argument("--model", help="Model name for this invocation")
    parser.add_argument(
        "--base-url", help="OpenAI-compatible endpoint for this invocation"
    )
    parser.add_argument(
        "-p", "--prompt", help="Run one request and exit, e.g. '/review src/'"
    )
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
    if args.prompt is not None:
        args.prompt = args.prompt.strip()
        if (
            args.command
            or not args.prompt
            or REPL.process_command(args.prompt) != "user_input"
        ):
            parser.error(
                "Use --prompt with a request, optionally prefixed by a mode such as /plan."
            )
    config_dir = get_config_dir()
    user_env = config_dir / ".env"

    if args.command == "config":
        if args.config_action == "set":
            config = load_config(config_dir)
            if args.key == "key":
                api_key = getpass.getpass("Enter your model provider API key: ").strip()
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
            config, key = load_connection(config_dir)
            if args.key in ("all", "config"):
                print(f"Model: {config.model}")
                print(f"Base URL: {config.base_url or '[not set]'}")
                print(f"LLM timeout: {config.llm_timeout}s")
                print("API Key: " + ("[set]" if key else "[not set]"))
            elif args.key == "key":
                print("API Key: " + ("[set]" if key else "[not set]"))
            elif args.key in ("base_url", "base-url", "url"):
                print(f"Base URL: {config.base_url or '[not set]'}")
            elif args.key == "model":
                print(f"Model: {config.model}")
            elif args.key in ("llm_timeout", "timeout"):
                print(f"LLM timeout: {config.llm_timeout}s")
            else:
                print(f"Unknown config key: {args.key}")
        elif args.config_action == "delete":
            config = load_config(config_dir)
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
            try:
                test_connection(config_dir)
            except LLMError as error:
                sys.exit(error.user_message)
        return

    config, api_key = prepare_connection(
        config_dir, model=args.model, base_url=args.base_url
    )
    if args.verbose:
        config.verbose = True

    controller = build_controller(config, api_key)
    repl = REPL(controller, verbose=config.verbose)
    controller.states["execute"].user_confirm = repl._confirm
    if args.prompt is not None:
        sys.exit(repl.run_once(args.prompt))
    repl.run()
