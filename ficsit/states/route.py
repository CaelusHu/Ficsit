import json
import re
from dataclasses import dataclass
from typing import ClassVar

from ficsit.context_builder import ContextBuilder
from ficsit.llm.client import LLMClient
from ficsit.states.base import State


@dataclass(frozen=True)
class RouteDecision:
    intent: str
    confidence: float
    requires_tools: bool


class RouteState(State):
    MIN_FALLBACK_CONFIDENCE = 0.75
    CODING_KW: ClassVar[list[str]] = [
        "创建",
        "实现",
        "修改",
        "修复",
        "添加",
        "删除",
        "清空",
        "清理",
        "移除",
        "删掉",
        "重构",
        "测试",
        "验证",
        "开发",
        "生成",
        "编写",
        "写",
        "删",
        "改",
        "加",
    ]
    READ_ACTION_KW: ClassVar[list[str]] = [
        "解释",
        "查看",
        "搜索",
        "核对",
        "检查",
        "读取",
        "查一下",
        "查询",
        "看看",
        "列出",
    ]
    READ_TARGET_KW: ClassVar[list[str]] = [
        "代码",
        "函数",
        "文件",
        "目录",
        "文件夹",
        "项目",
        "仓库",
        "code",
        "function",
        "file",
        "directory",
        "folder",
        "project",
        "repository",
        "repo",
    ]
    AMBIGUOUS_OPERATION_KW: ClassVar[list[str]] = [
        "操作",
        "处理",
        "动手",
        "开始做",
        "继续做",
        "做这个",
        "修这点",
        "解决这个",
    ]
    STATUS_KW: ClassVar[list[str]] = [
        "报告进度",
        "进度",
        "当前状态",
        "创建到哪",
        "到哪了",
        "任务完成了吗",
    ]
    NEG_KW: ClassVar[list[str]] = [
        "不",
        "没",
        "无需",
        "不用",
        "不要",
        "别",
        "免",
        "无",
        "非",
        "不必",
        "切勿",
        "not",
        "don't",
        "do not",
        "no",
        "never",
        "shouldn't",
        "won't",
        "can't",
        "without",
    ]
    QUESTION_KW: ClassVar[list[str]] = [
        "吗",
        "？",
        "?",
        "是否",
        "能否",
        "为什么",
        "怎么",
        "如何",
        "是什么",
        "有哪些",
        "有什么",
        "哪些",
    ]
    REQUEST_PREFIX_RE: ClassVar[re.Pattern[str]] = re.compile(
        r"^(?:好的[,，]?\s*)?(?:请(?!问)|请你|请帮我|帮我|给我|把|现在|立即|马上|先|再|开始|继续)"
    )
    ENGLISH_STATUS_RE: ClassVar[re.Pattern[str]] = re.compile(
        r"\b(?:status|progress)\b"
    )
    ENGLISH_CODING_RE: ClassVar[re.Pattern[str]] = re.compile(
        r"\b(?:create|implement|fix|add|write|modify|delete|refactor|build|make|generate|patch|test)\b"
    )
    ENGLISH_READ_RE: ClassVar[re.Pattern[str]] = re.compile(
        r"\b(?:read|explain|show|find|search|list|inspect|check)\b"
    )
    ENGLISH_REQUEST_RE: ClassVar[re.Pattern[str]] = re.compile(
        r"^(?:please\s+)?(?:create|implement|fix|add|write|modify|delete|refactor|build|make|generate|patch|test)\b"
    )
    PATH_RE: ClassVar[re.Pattern[str]] = re.compile(
        r"(?:^|[\s`'\"])(?:\.?\.?/)?[\w.-]+\.[a-z0-9]{1,8}(?:$|[\s`'\"，。！？,:;])",
        re.IGNORECASE,
    )
    ROUTER_PROMPT = """Classify the user's current intent for a coding-agent harness.

Return exactly one JSON object with this schema:
{"intent":"chat|read|coding","requires_tools":true|false,"confidence":0.0}

Definitions:
- coding: the user asks the agent to create, modify, delete, execute, test, or otherwise change workspace state.
- read: the user asks the agent to inspect or explain actual workspace files without changing them.
- chat: ordinary conversation, conceptual questions, capability questions, or references to a coding action that are only background rather than a request to perform it.

Examples:
- "清理项目后你还能正常对话吗？" -> chat, false
- "请清理当前项目" -> coding, true
- "刚才清理了哪些文件？" -> read, true
- "清理是什么意思？" -> chat, false
- "读取 app.py 并解释" -> read, true
- "Can you delete app.py?" -> coding, true

Classify only. Do not answer the user and do not call tools."""

    def __init__(
        self,
        llm: LLMClient | None = None,
        context_builder: ContextBuilder | None = None,
        min_fallback_confidence: float = MIN_FALLBACK_CONFIDENCE,
    ):
        self.llm = llm
        self.context_builder = context_builder or ContextBuilder()
        self.min_fallback_confidence = min_fallback_confidence

    def _is_negated(self, text: str, kw: str, pos: int) -> bool:
        before = text[:pos]
        for neg in self.NEG_KW:
            neg_pos = before.rfind(neg)
            if neg_pos == -1:
                continue
            gap = pos - (neg_pos + len(neg))
            if gap <= 3:
                return True
        return False

    def _active_chinese_matches(self, text: str, keywords: list[str]) -> list[str]:
        return [
            keyword
            for keyword in keywords
            if (position := text.find(keyword)) >= 0
            and not self._is_negated(text, keyword, position)
        ]

    def is_status_request(self, user_input: str) -> bool:
        text = user_input.lower()
        return any(keyword in text for keyword in self.STATUS_KW) or bool(
            self.ENGLISH_STATUS_RE.search(text)
        )

    def is_coding_request(self, user_input: str) -> bool:
        """Return True only for high-confidence, explicit coding requests."""
        text = user_input.lower().strip()
        chinese_matches = self._active_chinese_matches(text, self.CODING_KW)
        english_matches = [
            match
            for match in self.ENGLISH_CODING_RE.finditer(text)
            if not self._is_negated(text, match.group(0), match.start())
        ]
        if not chinese_matches and not english_matches:
            return False

        if self._has_background_action(text) and not self._has_request_prefix(text):
            return False
        if self._has_request_prefix(text):
            return True
        if any(keyword in text for keyword in self.QUESTION_KW):
            return False

        starts_with_chinese_action = any(text.startswith(kw) for kw in chinese_matches)
        return starts_with_chinese_action or bool(self.ENGLISH_REQUEST_RE.search(text))

    def is_read_request(self, user_input: str) -> bool:
        text = user_input.lower().strip()
        chinese_actions = self._active_chinese_matches(text, self.READ_ACTION_KW)
        english_actions = [
            match
            for match in self.ENGLISH_READ_RE.finditer(text)
            if not self._is_negated(text, match.group(0), match.start())
        ]
        if not chinese_actions and not english_actions:
            return False

        has_target = any(keyword in text for keyword in self.READ_TARGET_KW) or bool(
            self.PATH_RE.search(text)
        )
        return has_target

    def run(self, context: dict) -> str:
        user_input = context.get("user_input", "")
        if self.is_status_request(user_input):
            return "status"
        if self.is_coding_request(user_input):
            return self._route(context, "coding", "deterministic", 1.0)
        if self.is_read_request(user_input):
            return self._route(context, "read", "deterministic", 1.0)
        if not self._has_operation_signal(user_input):
            return self._route(context, "chat", "deterministic", 1.0)

        decision = self._fallback_decision(context, user_input)
        if decision.confidence < self.min_fallback_confidence:
            return self._route(
                context,
                "chat",
                "llm_fallback_low_confidence",
                decision.confidence,
                False,
            )
        return self._route(
            context,
            decision.intent,
            "llm_fallback",
            decision.confidence,
            decision.requires_tools,
        )

    def _fallback_decision(self, context: dict, user_input: str) -> RouteDecision:
        if self.llm is None:
            return RouteDecision("chat", 0.0, False)
        messages = self.context_builder.build(context, self.ROUTER_PROMPT, user_input)
        result = self.llm.chat(messages)
        return self._parse_decision(result.content)

    @staticmethod
    def _parse_decision(content: str | None) -> RouteDecision:
        if not content:
            return RouteDecision("chat", 0.0, False)
        start = content.find("{")
        end = content.rfind("}")
        if start < 0 or end < start:
            return RouteDecision("chat", 0.0, False)
        try:
            payload = json.loads(content[start : end + 1])
            intent = str(payload.get("intent", "")).lower()
            confidence = float(payload.get("confidence", 0.0))
            requires_tools = payload.get("requires_tools", False)
        except (TypeError, ValueError, json.JSONDecodeError):
            return RouteDecision("chat", 0.0, False)
        if intent not in {"chat", "read", "coding"}:
            return RouteDecision("chat", 0.0, False)
        if not 0.0 <= confidence <= 1.0 or not isinstance(requires_tools, bool):
            return RouteDecision("chat", 0.0, False)
        if requires_tools != (intent in {"read", "coding"}):
            return RouteDecision("chat", 0.0, False)
        return RouteDecision(intent, confidence, requires_tools)

    def _has_operation_signal(self, user_input: str) -> bool:
        text = user_input.lower()
        return bool(
            self._active_chinese_matches(text, self.CODING_KW)
            or self._active_chinese_matches(text, self.READ_ACTION_KW)
            or any(keyword in text for keyword in self.AMBIGUOUS_OPERATION_KW)
            or any(
                not self._is_negated(text, match.group(0), match.start())
                for pattern in (self.ENGLISH_CODING_RE, self.ENGLISH_READ_RE)
                for match in pattern.finditer(text)
            )
        )

    def _has_request_prefix(self, text: str) -> bool:
        return bool(self.REQUEST_PREFIX_RE.search(text)) or bool(
            re.search(
                r"\b(?:please|can you|could you|would you)\b.*"
                r"(?:create|implement|fix|add|write|modify|delete|refactor|build|make|generate|patch|test)\b",
                text,
            )
        )

    def _has_background_action(self, text: str) -> bool:
        action_pattern = "|".join(re.escape(keyword) for keyword in self.CODING_KW)
        return bool(re.search(rf"(?:{action_pattern}).{{0,20}}?(?:之后|以后|以前|之前|后)", text))

    @staticmethod
    def _route(
        context: dict,
        intent: str,
        source: str,
        confidence: float,
        requires_tools: bool | None = None,
    ) -> str:
        context["intent"] = intent
        context["route_source"] = source
        context["route_confidence"] = confidence
        context["route_requires_tools"] = (
            intent in {"read", "coding"}
            if requires_tools is None
            else requires_tools
        )
        return {"coding": "clarify", "read": "read", "chat": "chat"}[intent]
