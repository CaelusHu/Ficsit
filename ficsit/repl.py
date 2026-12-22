import sys
from contextlib import redirect_stdout, suppress
from pathlib import Path

from ficsit.config import get_config_dir
from ficsit.controller import Controller
from ficsit.memory import MemoryManager
from ficsit.states.route import split_mode
from ficsit.welcome import show_welcome


class REPL:
    def __init__(self, controller: Controller, verbose: bool = False):
        self.controller = controller
        self.verbose = verbose
        self.context: dict | None = None

    def _confirm(self, msg: str) -> bool:
        """Ask user for confirmation. Returns True if approved."""
        try:
            response = input(f"  {msg}").strip().lower()
            return response in ("y", "yes")
        except (EOFError, KeyboardInterrupt):
            return False

    @staticmethod
    def process_command(cmd: str) -> str:
        cmd = cmd.lower().strip()
        mode, prompt = split_mode(cmd)
        if mode:
            return "user_input" if prompt else "missing_prompt"
        if cmd == "/help":
            return "show_help"
        elif cmd == "/status":
            return "show_status"
        elif cmd == "/memory":
            return "show_memory"
        elif cmd == "/clear":
            return "clear"
        elif cmd == "/exit":
            return "exit"
        elif cmd.startswith("/"):
            return "unknown"
        return "user_input"

    def show_help(self):
        print(
            "  Enter a request for automatic routing, or choose a mode for one request:"
        )
        print("  /chat   <request>   Answer without tools")
        print("  /read   <request>   Explore workspace files")
        print("  /review <request>   Review code for bugs and regressions (read-only)")
        print("  /plan   <request>   Propose an implementation plan (read-only)")
        print("  /code   <request>   Implement changes and run commands")
        print("  /status             Show the latest task, route and checks")
        print("  /memory             List saved summaries for this workspace")
        print("  /clear              Clear the current conversation")
        print("  /help               Show this help")
        print("  /exit               Exit Ficsit")

    def show_memory(self) -> None:
        directory = get_config_dir() / "memory"
        sessions = []
        if directory.is_dir():
            sessions = MemoryManager(directory).list_sessions(str(Path.cwd().resolve()))
        if not sessions:
            print("  No saved summaries for this workspace.")
        for session in sessions:
            print(f"  {session.timestamp}  {session.summary}")

    def show_status(self) -> None:
        result = self.controller.run("/status", self.context)
        self.context = result
        messages = result.get("messages", [])
        if messages and messages[-1].get("role") == "assistant":
            print(f"Ficsit: {messages[-1]['content']}")

    def handle_input(self, user_input: str) -> dict:
        print("  [...] Working...", flush=True)
        self._shown_llm_statuses: set[str] = set()
        self.controller.llm.set_status_callback(self._show_llm_status)
        is_status_request = self.controller.states["route"].is_status_request(
            user_input
        )
        try:
            result = self.controller.run(user_input, self.context)
        except Exception as e:  # noqa: BLE001 - REPL should report errors without exiting.
            print(f"  [✗] Error: {type(e).__name__}")
            return {
                "messages": [
                    {
                        "role": "assistant",
                        "content": "Request failed. Check the error above and try again.",
                    }
                ]
            }
        finally:
            self.controller.llm.set_status_callback(None)
        self.context = result
        if is_status_request:
            return result
        if error := result.get("last_llm_error"):
            result["messages"].append(
                {
                    "role": "assistant",
                    "content": (
                        f"{error.user_message} The task context was retained. Retry "
                        "when the service is available."
                    ),
                }
            )
            return result
        if result.get("all_validations_passed"):
            print("  [✓] All validations passed")
        elif result.get("max_retries_exhausted"):
            print("  [✗] Max retries exhausted")
        for evt in result.get("guardian_events", []):
            outcome = "approved" if evt.get("approved") else "blocked"
            print(f"  [!] Guardian: {evt['action']} {outcome} ({evt['intercept']})")
        return result

    def _show_llm_status(self, event: str) -> None:
        if event in self._shown_llm_statuses:
            return
        labels = {
            "connecting": "  Connecting...",
            "thinking": "  Thinking...",
        }
        if label := labels.get(event):
            self._shown_llm_statuses.add(event)
            print(label, flush=True)

    def run_once(self, prompt: str) -> int:
        with redirect_stdout(sys.stderr):
            result = self.handle_input(prompt)
        messages = result.get("messages", [])
        if messages and messages[-1].get("role") == "assistant":
            print(messages[-1]["content"])
        return 0 if result.get("task_status") == "completed" else 1

    def run(self):
        if sys.stdin.isatty() and sys.stdout.isatty():
            # Let input() erase wide characters as a unit on interactive terminals.
            with suppress(ImportError):
                import readline  # noqa: F401

        prompt = show_welcome(getattr(self.controller.llm, "model", "default"))

        while True:
            try:
                user_input = input(prompt).strip()
            except (EOFError, KeyboardInterrupt):
                print()
                break

            if not user_input:
                continue

            cmd_result = self.process_command(user_input)
            if cmd_result == "exit":
                print("Goodbye!")
                break
            elif cmd_result == "show_help":
                self.show_help()
                continue
            elif cmd_result == "show_status":
                self.show_status()
                continue
            elif cmd_result == "show_memory":
                self.show_memory()
                continue
            elif cmd_result == "clear":
                self.context = None
                print("  Conversation cleared.")
                continue
            elif cmd_result == "missing_prompt":
                print(f"  Usage: {user_input} <request>")
                continue
            elif cmd_result == "unknown":
                print(f"  Unknown command: {user_input}")
                continue

            context = self.handle_input(user_input)
            messages = context.get("messages", [])
            if messages:
                last = messages[-1]
                if last.get("role") == "assistant":
                    print(f"Ficsit: {last['content']}")
