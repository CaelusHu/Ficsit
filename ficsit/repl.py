from ficsit.controller import Controller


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
            print(f"  [✗] Error: {e}")
            self.context = None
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
        if (error := result.get("last_llm_error")) and not is_status_request:
            result["messages"].append(
                {
                    "role": "assistant",
                    "content": (
                        f"{error.user_message} The task context was retained; retry "
                        "when the service is available."
                    ),
                }
            )
            return result
        if result.get("all_validations_passed"):
            print("  [✓] All validations passed")
        elif result.get("max_retries_exhausted"):
            print("  [✗] Max retries exhausted")
        if result.get("guardian_events"):
            for evt in result["guardian_events"]:
                print(f"  [!] Guardian: {evt['action']} blocked ({evt['intercept']})")
        return result

    def _show_llm_status(self, event: str) -> None:
        if event in self._shown_llm_statuses:
            return
        labels = {
            #"connecting": "  Connecting...",
            #"thinking": "  Thinking...",
        }
        if label := labels.get(event):
            self._shown_llm_statuses.add(event)
            print(label, flush=True)

    def run(self):
        print("╭─  Ficsit v0.1.0   ─╮")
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
                self.show_status()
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
