from ficsit.states.base import State


class StatusState(State):
    def run(self, context: dict) -> str:
        messages = context.setdefault("messages", [])
        user_input = context.get("user_input", "")
        if user_input:
            messages.append({"role": "user", "content": user_input})

        if not context.get("task_id"):
            content = "当前没有可报告的任务记录。"
        else:
            content = self._format_status(context)

        messages.append({"role": "assistant", "content": content})
        return "idle"

    @staticmethod
    def _format_status(context: dict) -> str:
        lines = [
            f"任务 #{context['task_id']}",
            f"请求：{context.get('task_request', '未知')}",
            f"意图：{context.get('intent', '未知')}",
            f"状态：{context.get('task_status', '未知')}",
        ]

        if source := context.get("route_source"):
            lines.append(f"路由来源：{source}")

        stop_reason = context.get("stop_reason")
        if stop_reason:
            lines.append(f"结束原因：{stop_reason}")

        executed_tools = context.get("executed_tools", [])
        if executed_tools:
            lines.append(f"已执行工具：{', '.join(executed_tools)}")

        written_files = context.get("written_files", [])
        if written_files:
            lines.append(f"已写入文件：{', '.join(written_files)}")

        deleted_files = context.get("deleted_files", [])
        if deleted_files:
            lines.append(f"已删除文件：{', '.join(deleted_files)}")

        artifact = context.get("artifact")
        if isinstance(artifact, dict) and "test_exit_code" in artifact:
            exit_code = artifact["test_exit_code"]
            test_status = "通过" if exit_code == 0 else "失败"
            lines.append(f"测试：{test_status}（exit code {exit_code}）")
            if context.get("test_command"):
                lines.append(f"测试命令：{context['test_command']}")

        if error := context.get("last_llm_error"):
            lines.append(f"模型错误：{type(error).__name__}")

        if feedback := context.get("feedback"):
            lines.append(f"最近反馈：{feedback}")

        return "\n".join(lines)
