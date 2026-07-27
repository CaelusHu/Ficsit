import sys
from ficsit.controller import Controller


class REPL:
    def __init__(self, controller: Controller, verbose: bool = False):
        self.controller = controller
        self.verbose = verbose

    def _confirm(self, msg: str) -> bool:
        """Ask user for confirmation. Returns True if approved."""
        try:
            response = input(f"  {msg}").strip().lower()
            return response in ("y", "yes")
        except (EOFError, KeyboardInterrupt):
            return False

    def process_command(self, cmd: str) -> str:
        cmd = cmd.lower().strip()
        if cmd == "/help":
            return "show_help"
        elif cmd == "/status":
            return "show_status"
        elif cmd == "/memory":
            return "show_memory"
        elif cmd == "/exit":
            return "exit"
        elif cmd.startswith("/"):
            return "unknown"
        return "user_input"

    def show_help(self):
        print("  /help    - Show this help")
        print("  /status  - Show session status")
        print("  /memory  - Show memory summaries")
        print("  /exit    - Exit and save session")

    def handle_input(self, user_input: str) -> dict:
        result = self.controller.run(user_input)
        if result.get("all_validations_passed"):
            print("  [✓] All validations passed")
        elif result.get("max_retries_exhausted"):
            print("  [✗] Max retries exhausted")
        if result.get("guardian_events"):
            for evt in result["guardian_events"]:
                print(f"  [!] Guardian: {evt['action']} blocked ({evt['intercept']})")
        return result

    def run(self):
        print("╭─ Ficsit v0.1.0 ─╮")
        print("│                    │")
        print("│  Type /help for    │")
        print("│  commands          │")
        print("╰────────────────────╯")
        print()

        while True:
            try:
                user_input = input("You: ").strip()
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
                print("  Status: running")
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