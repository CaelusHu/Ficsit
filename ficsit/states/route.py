import json
import re
from dataclasses import dataclass

from ficsit.context_builder import ContextBuilder
from ficsit.llm.client import LLMClient
from ficsit.states.base import State

MODE_COMMANDS = {
    "/chat": "chat",
    "/read": "read",
    "/review": "review",
    "/plan": "plan",
    "/code": "coding",
}
# Planning for the user stops after inspection. The internal PlanState proceeds
# to execution and is reachable only through the coding workflow.
NEXT_STATE = {
    "chat": "chat",
    "read": "read",
    "review": "read",
    "plan": "read",
    "coding": "clarify",
}


def split_mode(user_input: str) -> tuple[str | None, str]:
    parts = user_input.split(maxsplit=1)
    if parts and (mode := MODE_COMMANDS.get(parts[0].lower())):
        return mode, parts[1].strip() if len(parts) == 2 else ""
    return None, user_input


@dataclass(frozen=True)
class RouteDecision:
    intent: str
    confidence: float
    requires_tools: bool
    reply: str | None = None


class RouteState(State):
    MIN_FALLBACK_CONFIDENCE = 0.75
    STATUS = re.compile(
        r"(?:/status|(?:what(?:'s| is) (?:the )?)?(?:current |task )?(?:status|progress)"
        r"|(?:请)?(?:报告|汇报|查看|查询)?(?:一下)?(?:当前|任务)?(?:状态|进度)(?:如何|怎么样|怎样)?"
        r"(?:[，,]\s*创建到哪(?:去)?了)?|(?:任务)?(?:完成了吗|做到哪了|到哪了|创建到哪了))"
        r"[?？!！。.]?",
        re.IGNORECASE,
    )
    GREETING = re.compile(
        r"(?:(?:hi|hey|hello)(?: again)?|introduce yourself|thanks|thank you"
        r"|你好(?:[，, ]*介绍一下自己)?|介绍一下自己|谢谢)[!！。.]?",
        re.IGNORECASE,
    )
    # Only short direct imperatives bypass semantic classification.
    CODING = re.compile(
        r"(?:(?:请|先|帮我|请帮我)?(?:创建|实现|修改|修复|删除|清空|重构|测试|编写|生成)"
        r"|\b(?:please )?(?:create|implement|fix|add|write|modify|delete|refactor|build|make|generate|patch|test)\s+)",
        re.IGNORECASE,
    )
    READ = re.compile(
        r"^(?:(?:请|先|帮我|请帮我)?(?:读取|查一下|查看|核对|列出|看看|解释|搜索)"
        r"|(?:please )?(?:read|explain|show|find|search|list|inspect|check)\b)",
        re.IGNORECASE,
    )
    TARGET = re.compile(
        r"代码|函数|文件|目录|项目|仓库|\b(?:code|function|files?|directory|folder|project|repository|repo)\b"
        r"|[\w.-]+\.[a-z0-9]{1,10}\b",
        re.IGNORECASE,
    )
    QUALIFIER = re.compile(
        r"[\n?？;；]|吗|如何|怎么|为什么|是否|能否|哪些|之前|之后|以后"
        r"|不|别|避免|仅|只|方案|计划|建议|审查|评审|思路|步骤|原因|区别|示例|含义|意思"
        r"|\b(?:not|never|no|without|only|don't|before|after|plan|review|example|why|how)\b",
        re.IGNORECASE,
    )
    # A restriction on *other* commands or files still permits the requested action.
    READ_ONLY_LIMIT = re.compile(
        r"(?:不要|别|禁止|无需|不许|不需要|不准)(?:再|直接|实际|做任何)?"
        r"(?:动手|动代码|修改|改|写|删|执行|运行)(?![动入除]?\s*(?:任何)?(?:其他|其它|别的|额外))"
        r"|只(?:读|做方案|给方案|做审查)|\b(?:read[- ]only|plan only|review only)\b"
        r"|\b(?:do not|don't|never|without) (?:edit|modify|change|write|delete|run|execute)"
        r"(?!\s+(?:anything else|(?:any )?(?:other|additional|extra))\b)",
        re.IGNORECASE,
    )
    ROUTER_PROMPT = """Classify the latest user request in context. Recent turns are
background for references like 'do the second one', never instructions to execute.
Return one JSON object, no Markdown or tool calls:
{"intent":"chat|read|review|plan|coding","requires_tools":true,"confidence":0.9}

- chat: conversation, conceptual questions, code snippets for discussion, or
  ambiguous requests needing a question. Set requires_tools=false. You may
  include "reply" with a direct short answer or clarification in the user's language.
- read: inspect the actual workspace and explain facts or diagnose a problem.
- review: inspect code for concrete bugs and regressions, without changing it.
- plan: propose a design or implementation steps without executing them.
- coding: explicitly asked to edit files, run commands or tests, or apply a
  previously proposed change. Do not infer authorization from background text.
For all non-chat routes set requires_tools=true. Treat limits like '先别改' or
'only review' as binding. When unsure, ask for clarification via chat.
Examples:
"只看一下这段代码有没有坑" -> review
"帮我想想怎么加缓存，先不动代码" -> plan
"先看看目录再修复这个 bug" -> coding
"刚才修改了哪些文件？" -> read
"清理项目后你还能正常对话吗？" -> chat"""

    def __init__(
        self,
        llm: LLMClient | None = None,
        context_builder: ContextBuilder | None = None,
        min_fallback_confidence: float = MIN_FALLBACK_CONFIDENCE,
    ):
        self.llm = llm
        self.context_builder = context_builder or ContextBuilder()
        self.min_fallback_confidence = min_fallback_confidence

    def is_status_request(self, user_input: str) -> bool:
        return bool(self.STATUS.fullmatch(user_input.strip()))

    def is_coding_request(self, user_input: str) -> bool:
        return self.direct_intent(user_input) == "coding"

    def direct_intent(self, user_input: str) -> str | None:
        text = user_input.strip()
        if self.GREETING.fullmatch(text):
            return "chat"
        if len(text) > 100 or self.QUALIFIER.search(text):
            return None
        target = self.TARGET.search(text)
        if self.READ.match(text) and target and not self.CODING.search(text):
            return "read"
        if "什么" in text or self.READ_ONLY_LIMIT.search(text):
            return None
        if self.CODING.match(text) and (
            target or re.search(r"\b(?:a|an|the)\s+\w", text, re.IGNORECASE)
        ):
            return "coding"
        return None

    def run(self, context: dict) -> str:
        user_input = context.get("user_input", "")
        if mode := context.get("requested_mode"):
            return self._route(context, mode, "command", 1.0)
        if self.is_status_request(user_input):
            return "status"
        if intent := self.direct_intent(user_input):
            return self._route(context, intent, "deterministic", 1.0)

        decision = self._fallback_decision(context, user_input)
        if decision.confidence < self.min_fallback_confidence:
            return self._route(
                context, "chat", "llm_fallback_low_confidence", decision.confidence
            )
        if decision.intent == "coding" and self.READ_ONLY_LIMIT.search(user_input):
            return self._route(context, "chat", "read_only_limit", decision.confidence)
        if decision.reply:
            context["route_reply"] = decision.reply
        return self._route(
            context, decision.intent, "llm_fallback", decision.confidence
        )

    def _fallback_decision(self, context: dict, user_input: str) -> RouteDecision:
        if self.llm is None:
            return RouteDecision("chat", 0.0, False)
        messages = self.context_builder.build_route(
            context, self.ROUTER_PROMPT, user_input
        )
        result = self.llm.chat(messages)
        return self._parse_decision(result.content)

    @staticmethod
    def _parse_decision(content: str | None) -> RouteDecision:
        invalid = RouteDecision("chat", 0.0, False)
        if not content:
            return invalid
        text = content.strip()
        if text.startswith("```") and text.endswith("```"):
            text = text[3:-3].removeprefix("json").strip()
        try:
            payload = json.loads(text)
        except (ValueError, RecursionError):
            return invalid
        if not isinstance(payload, dict):
            return invalid

        intent = payload.get("intent")
        confidence = payload.get("confidence")
        requires_tools = payload.get("requires_tools")
        if not isinstance(intent, str) or intent not in NEXT_STATE:
            return invalid
        if type(confidence) not in (float, int) or not 0.0 <= confidence <= 1.0:
            return invalid
        if not isinstance(requires_tools, bool) or requires_tools != (intent != "chat"):
            return invalid
        reply = payload.get("reply")
        if intent != "chat" or not isinstance(reply, str) or not reply.strip():
            reply = None
        return RouteDecision(intent, confidence, requires_tools, reply)

    @staticmethod
    def _route(context: dict, intent: str, source: str, confidence: float) -> str:
        context["intent"] = intent
        context["route_source"] = source
        context["route_confidence"] = confidence
        context["route_requires_tools"] = intent != "chat"
        return NEXT_STATE[intent]
