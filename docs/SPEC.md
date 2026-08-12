# Ficsit — Coding Agent Harness 设计文档

## 1. 问题陈述

### 1.1 要解决的问题

当 LLM 能完成大部分"思考"工作时，如何构建一个稳定、可靠、可治理的编码智能体系统？核心等式是 **Agent = LLM + Harness**——LLM 只负责"决定下一步做什么"，其余工程（上下文组织、工具分发、治理拦截、反馈闭环、记忆管理）都需要由 harness 代码实现。

Ficsit 是一个自实现的 Coding Agent Harness，它的核心命题是：**当 LLM 生成代码后，如何通过客观的反馈信号驱动自我修正，并在危险操作前进行拦截？**

### 1.2 目标用户

- 使用 AI 辅助编码的开发者，希望 agent 不仅能生成代码，还能自动验证、测试、修正
- 对 agent 行为有安全顾虑，需要危险动作拦截机制的用户
- 需要跨会话持续协作、不想每次都从头交代上下文的用户

### 1.3 为什么值得做

现成的 agent 框架（LangChain、AutoGen、CrewAI）提供了高层抽象，但其核心 loop、治理、反馈机制是框架内定的，用户无法深入理解或定制。Ficsit 从零实现 harness 内核，让开发者获得对 agent 行为全流程的掌控力——这正是课程"当 LLM 能完成大部分编码时，工程师的价值落在 harness 这层工程"的命题实践。

## 2. 用户故事

1. **作为开发者**，我想启动 `ficsit` 后进入 REPL 界面，输入自然语言需求，让 agent 自动完成编码任务，以便减少手动编码的重复劳动。

2. **作为开发者**，当 agent 生成的代码有测试失败时，我希望它能自动分析失败原因并尝试修正，而不是直接报错退出，以便减少我的人工介入。

3. **作为开发者**，当 agent 尝试执行危险操作（如删除文件或安装包）时，我希望它能在执行前暂停并询问我的确认，以防止意外破坏。

4. **作为开发者**，当我再次打开项目时，我希望 ficsit 能记住上次会话的进度和决策，以便我可以从中断处继续工作。

5. **作为开发者**，当 agent 连续多次修正失败时，我希望它能停止自动修正并向我报告问题，而不是无限循环浪费 token。

6. **作为开发者**，我希望 ficsit 的 API Key 能通过安全方式录入，不会被泄露到 shell history 或 git 提交中。

## 3. 功能规约

### 3.1 REPL 交互

| 输入 | 行为 | 输出 |
|------|------|------|
| 自然语言需求 | 进入 Clarify 状态，追问需求细节 | 需求确认信息 |
| `/help` | 显示帮助信息 | 命令列表 |
| `/status` | 显示当前会话状态 | token 用量、重试次数、当前状态 |
| `/config` | 查看/修改配置 | 配置内容 |
| `/memory` | 查看历史会话摘要 | 摘要列表 |
| `/exit` | 退出并生成会话摘要 | 退出提示 |

**边界条件：** 空输入忽略；命令大小写不敏感；长时间无输入自动超时提醒。

### 3.2 反馈闭环

- VerifyState 按顺序运行注册的 Validator（TestValidator、LintValidator）
- 任一 Validator 失败 → 调用 FailureClassifier 分析失败原因
- FailureClassifier 返回 `(failure_type, suggestion, confidence)`
- 若 `retry_count < max_retries`（默认 3）→ 将修正反馈注入下一轮 LLM 调用，重新进入 ExecuteState
- 若 `retry_count >= max_retries` → 进入 ReportState，向用户报告问题

**错误处理：** Validator 本身执行异常（如命令不存在）→ 跳过该 Validator，不影响其他校验器；全部异常 → 直接上报用户。

### 3.3 治理护栏

- Guardian 在 ExecuteState 执行工具前拦截检查
- 匹配规则按优先级：critical deny > high ask > medium ask
- 拦截结果：`deny`（直接拒绝）、`ask`（暂停询问用户确认）
- 用户对 `ask` 的响应：`y` 放行、`n` 拒绝

**错误处理：** 规则匹配异常（如正则解析失败）→ 默认放行并记录日志，避免误拦截阻碍正常操作。

### 3.4 凭据管理

- 首次运行检查 `.env` 文件中是否存在 `OPENAI_API_KEY`
- 若不存在 → 提示用户输入（`getpass` 隐藏输入）
- 写入 `.env` 文件，自动检查并加入 `.gitignore`
- 管理命令：`ficsit config set key`、`ficsit config show key`、`ficsit config delete key`

**边界条件：** `.env` 文件写入失败 → 提示用户手动创建；`.gitignore` 不存在则创建。

### 3.5 记忆

- 退出 REPL 时，Controller 调用 LLM 生成结构化会话摘要
- 摘要写入 `~/.ficsit/memory/session_{id}.json`
- 下次启动同一项目时，加载最近会话摘要并注入 system prompt
- 最多保留 50 条历史摘要，超出时删除最旧的

**错误处理：** 摘要生成失败 → 静默跳过，不阻塞退出；摘要文件损坏 → 跳过该文件，加载下一个可用摘要。

### 3.6 工具集

| 工具 | 参数 | 输出 |
|------|------|------|
| `read_file` | `path`, `offset?`, `limit?` | 文件内容 |
| `write_file` | `path`, `content`, `mode?` | 写入结果 |
| `delete_file` | `path` | 删除 workspace 内的单个文件 |
| `run_shell` | `command`, `timeout?` | stdout, stderr, exit_code |
| `run_test` | `path?`, `args?` | 测试结果 |
| `list_dir` | `path` | 文件列表 |
| `search_files` | `pattern`, `path?` | 匹配文件路径列表 |
| `grep_code` | `pattern`, `include?`, `path?` | 匹配行列表 |
| `read_lines` | `path`, `start`, `end` | 指定行内容 |

Ficsit 启动时将当前工作目录解析并固定为本次进程的 workspace root。所有文件路径都相对于该目录解析，也允许使用 workspace 内的绝对路径；任何 `..`、绝对路径或符号链接解析后落到 workspace 外的操作都会被拒绝。`write_file` 直接写入 workspace，不再隐式添加 `CODE/` 前缀。`run_shell` 和 `run_test` 的工作目录同样固定为 workspace。

**错误处理：** 文件不存在 → 返回明确错误信息，不抛异常；shell 命令超时 → 终止进程并返回错误；路径越界（超出启动目录）→ 工具和 Guardian 双重拒绝。

## 4. 非功能性需求

### 4.1 性能

- REPL 启动时间 < 1s（不含首次 LLM 调用）
- 单次 LLM 调用超时默认 30s，可配置
- 工具执行超时默认 30s，可配置

### 4.2 安全（含凭据威胁模型）

| 威胁 | 风险说明 | 对策 |
|------|---------|------|
| `.env` 为明文 | 文件未加密，可被有文件读取权限的进程读取 | 自动加入 `.gitignore`；文档注明风险 |
| 进程环境可见 | 同一进程树的子进程可通过 `/proc/pid/environ` 读取 | 运行时最小化子进程调用；使用 `getpass` 隐藏输入 |
| shell history 泄露 | 用户手动 `export KEY=xxx` 会进入 history | 不使用命令行参数传递 key；文档警告 |
| git 提交泄露 | 代码中硬编码或误提交 `.env` | Guardian 规则拦截 `API_KEY`、`sk-` 等模式写入代码 |
| 工具越权 | 工具执行超出项目目录的操作 | Guardian 路径边界检查，`os.path.abspath` 解析后判断 |

这里的 workspace 边界是 harness 文件工具的权限边界，不是操作系统进程沙箱。`run_shell` 启动的子进程以 workspace 为 `cwd`，但当前版本尚不能从操作系统层面阻止该进程主动访问 workspace 外的文件；真实执行不受信任代码前仍需容器或系统沙箱。

### 4.3 可用性

- 首次运行自动引导录入 API Key
- 错误信息明确可读，包含解决建议
- 危险操作拦截时说明原因和可选操作

### 4.4 可观测性

- 每步操作显示执行状态（`✓` / `✗` 等符号）
- 支持 `--verbose` 模式输出详细日志
- 会话结束时生成 token 用量统计

## 5. 系统架构

### 5.1 组件图

```
┌─────────────────────────────────────────────────────────┐
│                       CLI (REPL)                        │
│  ┌────────────────────────────────────────────────────┐  │
│  │                    Controller                      │  │
│  │  ┌──────────┐  ┌──────┐  ┌─────────┐  ┌────────┐  │  │
│  │  │ Clarify  │→│ Plan │→│ Execute │→│ Verify │  │  │
│  │  │  State   │  │State │  │  State  │  │ State  │  │  │
│  │  └──────────┘  └──────┘  └────┬────┘  └───┬────┘  │  │
│  │                               │           │        │  │
│  │                        ┌──────▼───┐ ┌─────▼─────┐  │  │
│  │                        │ Guardian │ │ Validator  │  │  │
│  │                        │  (护栏)   │ │  (校验器)  │  │  │
│  │                        └──────────┘ └─────┬─────┘  │  │
│  │                                     ┌─────▼─────┐  │  │
│  │                                     │Classifier │  │  │
│  │                                     │ (分类器)   │  │  │
│  │                                     └─────┬─────┘  │  │
│  │                                           │        │  │
│  │              ┌────────────────────────────┘        │  │
│  │              │  (修正重试 → 回到 Execute)           │  │
│  └──────────────┼─────────────────────────────────────┘  │
│                 ▼                                       │
│          ┌─────────────┐                                │
│          │ LLM Client  │  ← 可 mock 的抽象层            │
│          └─────────────┘                                │
└─────────────────────────────────────────────────────────┘
```

### 5.2 数据流

```
用户输入 → Controller → 确定性路由 → 必要时 LLM fallback
  → ChatState / ReadState / ClarifyState → PlanState
  → ExecuteState → Guardian(检查) → ToolRegistry(执行)
  → VerifyState(Validators → Classifier)
  → 判断: 修正? → 回到 ExecuteState
  → 完成? → ReportState → 输出给用户 → 等待下一条输入
```

### 5.3 混合意图路由

RouteState 使用“确定性规则 + LLM fallback”：

- `/status` 和明确的进度询问直接进入 StatusState，不调用 LLM。
- 带有明确请求结构的创建、修改、删除和测试命令直接进入 coding。
- 明确要求检查实际文件或目录的请求直接进入 read。
- 没有操作信号的普通消息直接进入 chat。
- 包含操作词但无法由高置信度规则确定主意图时，调用 LLM 返回仅供内部使用的 `intent`、`requires_tools` 和 `confidence` JSON；该 JSON 不写入对话历史。
- fallback 置信度低于 `0.75`、JSON 无效、intent 不受支持或工具需求与 intent 冲突时，一律回落到 chat，避免误触发文件操作。

例如，“请清理当前项目”由规则直接进入 coding；“清理项目后你还能正常对话吗？”包含操作词但操作只是背景，因此由 fallback 判为 chat。一次用户任务即使因 fallback 增加模型调用，REPL 仍只显示一组 `Connecting...` 和 `Thinking...`。

### 5.4 模型上下文构建

每次调用 LLM 前，`ContextBuilder` 统一组装模型可见上下文：

- 不可由 task context 或配置覆盖的 `vendor_system_prompt()` 产品级骨架
- 当前状态的行为规则，以及工具使用和结果确认规则
- 当前 intent、已确认需求、活动计划、最近验证反馈和重试状态
- 保持顺序的对话历史与 assistant tool call / tool result 对
- 当前状态新增的用户请求或执行指令

OpenAI 兼容客户端使用流式响应：每轮用户任务的首次请求发起时 REPL 显示一次 `Connecting...`，收到首个响应事件后显示一次 `Thinking...`，即使内部状态机需要多次模型调用也不重复提示。连接、超时、服务端和请求错误会转换为不同的 LLM 错误类型；可恢复错误会保留当前任务上下文，等待用户重试。

当当前模型请求不携带工具定义时，ContextBuilder 会把历史 tool call/result 转成普通文本记录，避免向严格的 OpenAI 兼容中转发送孤立的工具协议消息；ExecuteState 携带完整工具定义时仍保留原生协议，以支持同一执行循环中的工具结果回填。

ReadState 支持多轮只读工具调用，例如先 `list_dir`，再逐个 `read_file`，最后基于所有工具结果回答。默认最多执行 20 次只读工具调用；模型首次只口头描述而未调用工具时，会收到一次内部工具提醒。

终端展示使用的 `[chat]`、`[read]`、`[coding]` 标签只加在每轮最终交给用户的 assistant 回复上，且不会回填给模型。当前版本保留完整历史，尚未实现摘要或裁剪策略。

Controller 将每个非澄清续答视为新任务：保留 `messages` 对话记录，但重置计划、验证、工具执行、Guardian 结果与重试等 task-scoped 状态。只有 `awaiting_clarification` 为真时，用户输入才会继续同一个任务。

`/status` 与自然语言进度查询进入确定性的 `StatusState`，不会调用 LLM，也不会触发新任务重置。它直接读取最近任务的请求、意图、生命周期、工具、写入文件和测试结果；REPL 在任务完成后保留这些字段，直到下一条普通任务开始。

每次 `Controller.run()` 还会写入显式判停信息：`turn_status` 表示本轮是已回答、等待用户、完成、阻止、失败还是超限；`task_status` 表示 task 是进行中、等待用户、完成、阻止或失败；`stop_reason` 给出终止原因。澄清问题只暂停本轮，task 仍等待用户；验证成功、Guardian 拒绝、验证失败和调用上限才结束 task。

成功的 `write_file` 后，ExecuteState 会要求 agent 使用 `run_shell` 对生成的程序执行一次有代表性的简单测试。`run_shell` 与 `run_test` 的 stdout 和 exit code 都会作为测试产物进入 VerifyState。所有成功的 coding task 都会经过 `SummarizeState` 再调用一次 LLM，生成最终的完成摘要；摘要必须如实说明测试是否运行及其结果。若模型在一次提醒后仍未测试，才允许简单写入任务以 `unvalidated_completion` 完成。

如果 coding 的 Execute 阶段尚未调用任何工具却只返回文字，循环会追加一次内部工具提醒并重试；再次没有工具调用才会进入原有的未完成判定，避免无穷重试。

### 5.5 外部依赖

| 依赖 | 用途 | 是否必需 |
|------|------|---------|
| OpenAI API | LLM 推理 | 运行时必需 |
| `openai` Python SDK | LLM 调用封装 | 运行时必需 |
| `python-dotenv` | `.env` 文件加载 | 运行时必需 |
| `pytest` | 测试框架 | 仅开发时 |

## 6. 数据模型

```python
@dataclass
class Message:
    role: str
    content: str | None
    tool_calls: list[ToolCall] | None = None
    tool_call_id: str | None = None


@dataclass
class ToolCall:
    id: str
    name: str
    arguments: dict


@dataclass
class Action:
    tool_name: str
    arguments: dict
    raw: str


@dataclass
class GuardResult:
    intercepted: bool
    intercept: str | None
    reason: str | None
    modified_action: Action | None = None


@dataclass
class ValidationResult:
    passed: bool
    validator_name: str
    message: str
    details: dict


@dataclass
class ClassifierResult:
    failure_type: str
    confidence: float
    suggestion: str | None


@dataclass
class MemorySummary:
    session_id: str
    timestamp: str
    project: str
    summary: str
    decisions: list[str]
    completed_tasks: list[str]
    pending_tasks: list[str]
    conventions: list[str]


@dataclass
class ChatResult:
    content: str | None
    tool_calls: list[ToolCall] | None = None
    usage: dict | None = None
```

## 7. 凭据与分发设计

### 7.1 凭据存储

- **方案：** `.env` 文件 + `python-dotenv` 加载
- **录入流程：** 首次运行检查 `OPENAI_API_KEY` → 不存在则用 `getpass` 隐藏输入 → 写入 `.env` → 自动加入 `.gitignore`
- **管理命令：** `ficsit config set key`（录入）、`ficsit config show key`（显示状态）、`ficsit config delete key`（删除）
- **威胁模型：** 见 §4.2 安全一节

### 7.2 分发

- **形态：** PyPI 包
- **安装：** `pip install ficsit`
- **运行：** `ficsit`
- **平台：** Python 3.11+，跨平台（macOS / Windows / Linux）

## 8. 技术选型与理由

| 维度 | 选择 | 理由 |
|------|------|------|
| 语言 | Python 3.11+ | LLM SDK 生态成熟，`pytest` 完备，`tomllib` 3.11+ 内置 |
| LLM 供应商 | OpenAI | Function Calling 原生支持，`openai` SDK 稳定 |
| 配置格式 | TOML | Python 3.11+ 内置 `tomllib`，零额外依赖 |
| 凭据存储 | `.env` + `python-dotenv` | 跨平台，简单，用户熟悉 |
| 测试框架 | pytest | 社区标准，fixture/parametrize 支持良好 |
| CLI 框架 | argparse | 标准库自带，零额外依赖 |
| 分发 | PyPI (setuptools) | 生态最普及，安装便捷 |

## 9. 验收标准

| 功能 | 验收标准 |
|------|---------|
| REPL 交互 | `ficsit` 启动后进入 REPL，输入需求后 agent 开始工作，输出结果后等待下一条输入 |
| 反馈闭环 | 注入一个测试失败 → agent 自动分析并修正 → 修正后测试通过；注入 3 次连续失败 → 第 4 次停止修正并上报 |
| 治理护栏 | 危险命令被拦截并询问用户确认；安全命令正常执行 |
| 凭据管理 | 首次运行引导录入 API Key（隐藏输入），`.env` 自动加入 `.gitignore`，`show key` 不暴露明文 |
| 记忆 | 退出后生成会话摘要；再次启动同一项目时加载摘要并注入 system prompt |
| 工具集 | 9 个标准工具均可注册、执行、返回结果，并限制文件路径在启动 workspace 内 |
| 测试 | `pytest tests/ -v` 一键运行，所有 mock LLM 测试不依赖网络和真实 LLM |

## 10. 风险与未决问题

| 风险 | 影响 | 缓解措施 |
|------|------|---------|
| LLM 输出格式不稳定 | 解析 tool_calls 失败 | 重试解析逻辑，fallback 要求 LLM 重新输出 |
| .env 明文存储 | 凭据泄露 | 文档说明风险，自动 `.gitignore`，Guardian 拦截硬编码 |
| 工具执行超时 | 用户长时间等待 | 默认 timeout 30s，可配置 |
| shell 不是 OS 沙箱 | 子进程仍可能主动访问 workspace 外资源 | 固定 cwd；生产环境使用容器或系统沙箱 |
| 会话摘要生成失败 | 记忆丢失 | 静默失败，不阻塞退出 |
| 状态机死循环 | 无限消耗 token | 重试计数器上限 + 全局最大轮次 20 轮 |
| Python 版本兼容 | 用户 Python 过低 | `requires-python = ">=3.11"`，CI 多版本测试 |

## 11. 领域与机制设计（Coding Agent Harness）

### 11.1 主要贡献维度：反馈闭环

选择反馈闭环作为主要贡献维度，理由：

1. **天然由代码构成**：校验器（Validator）是确定性代码，失败分类器（Classifier）是代码逻辑 + LLM 辅助分析，修正反馈注入是纯代码——三个环节均可 mock LLM 进行单测。
2. **最体现 harness 工程深度**：验证 → 分类 → 修正 → 重验证的循环，是 agent 区别于"一次性生成"的核心能力。
3. **与治理护栏互补**：反馈闭环管"做对了没有"，治理护栏管"能不能做"，两者构成完整的 agent 行为管控体系。

### 11.2 反馈信号设计

- **TestValidator**：运行 `pytest`，解析输出，判定通过/失败
- **LintValidator**：运行 `ruff`（或等价工具），解析输出，判定代码风格合规
- **FailureClassifier**：分析 Validator 输出的 message 和 details，分类为 `TEST_FAIL`（测试断言失败）、`TEST_ERROR`（测试代码报错）、`LINT_ERROR`（代码风格问题）、`UNKNOWN`（无法归类）
- 修正反馈注入：将分类结果格式化为 `[FEEDBACK]` 前缀的结构化文本，注入下一轮 LLM 调用的 system prompt

### 11.3 危险动作设计

见 §3.3 治理护栏，完整分类已在 brainstorming 中细化（文件系统/Shell/网络/代码生成/边界安全五类）。所有规则由代码实现，不依赖 LLM 判断。

### 11.4 所需工具

标准集 9 个工具（read_file, write_file, delete_file, run_shell, run_test, list_dir, search_files, grep_code, read_lines），满足 coding 场景的基本操作需求。

### 11.5 记忆需求

会话摘要记忆，按需加载（启动时加载最近摘要注入 system prompt），而非全量载入所有历史会话。

### 11.6 机制编码实现（呼应 §A.4）

| 机制 | 实现方式 | 单测验证方法 |
|------|---------|-------------|
| 反馈闭环 | Validator 基类 + 子类 + FailureClassifier 代码 | 构造 mock 产物 + Validator 验证；注入 mock 失败 + Classifier 断言分类 |
| 治理护栏 | Guardian 类 + GuardRule 规则列表 | 构造 Action 对象 + Guardian.check() 断言拦截结果 |
| 工具分发 | ToolRegistry 注册 + 执行 | 注册 mock tool + 断言执行结果 |
| 记忆 | Memory 类 + 文件读写 | 构造 MemorySummary + 写入 + 加载断言一致性 |
| 状态机 | Controller + State 模式 | 注入 MockLLMClient + 断言状态流转路径 |
