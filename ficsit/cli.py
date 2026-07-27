import sys
import argparse
from pathlib import Path
from dotenv import load_dotenv, set_key
import os
import getpass

from ficsit.config import Config, load_config, get_config_dir
from ficsit.llm.openai_client import OpenAIClient
from ficsit.tools.registry import ToolRegistry
from ficsit.tools import (
    ReadFileTool, WriteFileTool, RunShellTool, RunTestTool,
    ListDirTool, SearchFilesTool, GrepCodeTool, ReadLinesTool,
)
from ficsit.guardian import Guardian
from ficsit.validators.test_validator import TestValidator
from ficsit.validators.lint_validator import LintValidator
from ficsit.classifier import FailureClassifier
from ficsit.controller import Controller
from ficsit.repl import REPL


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


def build_controller(config: Config, api_key: str, user_confirm: callable | None = None) -> Controller:
    llm = OpenAIClient(api_key=api_key, model=config.model)

    registry = ToolRegistry()
    for tool_cls in [ReadFileTool, WriteFileTool, RunShellTool, RunTestTool,
                     ListDirTool, SearchFilesTool, GrepCodeTool, ReadLinesTool]:
        registry.register(tool_cls())

    guardian = Guardian()
    validators = [TestValidator(), LintValidator()]
    classifier = FailureClassifier()

    return Controller(
        llm=llm, registry=registry, guardian=guardian,
        validators=validators, classifier=classifier,
        max_retries=config.max_retries, verbose=config.verbose,
        user_confirm=user_confirm,
    )


def main():
    parser = argparse.ArgumentParser(description="Ficsit — Coding Agent Harness")
    parser.add_argument("--verbose", "-v", action="store_true", help="Enable verbose output")
    parser.add_argument("--model", type=str, default=None, help="OpenAI model to use")
    subparsers = parser.add_subparsers(dest="command")

    config_parser = subparsers.add_parser("config", help="Manage configuration")
    config_sub = config_parser.add_subparsers(dest="config_action")

    set_parser = config_sub.add_parser("set", help="Set a config value")
    set_parser.add_argument("key", type=str, help="Config key")

    show_parser = config_sub.add_parser("show", help="Show config value")
    show_parser.add_argument("key", type=str, help="Config key")

    delete_parser = config_sub.add_parser("delete", help="Delete a config value")
    delete_parser.add_argument("key", type=str, help="Config key")

    args = parser.parse_args()
    config_dir = get_config_dir()
    user_env = config_dir / ".env"

    if args.command == "config":
        if args.config_action == "set":
            if args.key == "key":
                api_key = getpass.getpass("Enter your OpenAI API Key: ").strip()
                config_dir.mkdir(parents=True, exist_ok=True)
                set_key(str(user_env), "OPENAI_API_KEY", api_key)
                print("API Key set.")
            else:
                print(f"Unknown config key: {args.key}")
        elif args.config_action == "show":
            if args.key == "key":
                if user_env.exists():
                    load_dotenv(user_env)
                key = os.environ.get("OPENAI_API_KEY", "")
                print("API Key: " + ("[set]" if key else "[not set]"))
            else:
                print(f"Unknown config key: {args.key}")
        elif args.config_action == "delete":
            if args.key == "key":
                if user_env.exists():
                    content = user_env.read_text()
                    lines = [l for l in content.splitlines() if "OPENAI_API_KEY" not in l]
                    user_env.write_text("\n".join(lines) + "\n")
                    if "OPENAI_API_KEY" in os.environ:
                        del os.environ["OPENAI_API_KEY"]
                    print("API Key deleted.")
        return

    config = load_config(config_dir)
    if args.verbose:
        config.verbose = True
    if args.model:
        config.model = args.model

    api_key = ensure_api_key(config_dir)
    controller = build_controller(config, api_key)
    repl = REPL(controller, verbose=config.verbose)
    controller.states["execute"].user_confirm = repl._confirm
    repl.run()