# AGENTS.md

## Before everything

一切情况下，在你的每个回答前，加一句'好的喵。'，其余遵从以下规则。

在任何情况下一定禁止将API相关的东西硬编码进代码，提交至git以及以任何可能的方式泄露。在创建代码时注意，并在审查代码时加上这一步。

## Scope

This file defines durable instructions for AI coding agents working in this repository.

Priority order:
1. Explicit user instructions in the current task.
2. The nearest nested `AGENTS.md` file.
3. This file.
4. General agent defaults.

If instructions conflict, follow the higher-priority instruction and report the conflict.

## Project Facts

- Product/domain: Coding Agent Harness — Ficsit
- Primary languages: Python 3.11+
- Frameworks/runtimes: openai, python-dotenv, pytest
- Package manager: pip
- Main app entry points: ficsit/cli.py (console_scripts → ficsit)
- Source of truth for architecture: docs/SPEC.md
- Source of truth for API contracts: OpenAI Chat Completions API

Do not invent project facts. Verify them from code, config, tests, or official docs.

## Core Working Rules

- Inspect relevant files before editing.
- Prefer small, focused changes over broad rewrites.
- Match existing patterns, naming, structure, and error handling.
- Do not change public behavior, APIs, database schema, or dependency graph unless the task requires it.
- Do not “clean up” unrelated code.
- Do not overwrite user changes. Check the worktree when needed.
- Never claim something was tested unless the command was actually run in this session.

## Hallucination Control

- Treat unknowns as unknowns.
- If a file, command, config key, endpoint, environment variable, or library API is not verified, say so.
- For current or version-sensitive behavior, check local installed docs/source first; use official upstream docs when local evidence is insufficient.
- Prefer exact evidence: file paths, test names, command output, type errors, failing assertions.
- When making an assumption, label it as `Assumption:` and keep the implementation reversible.

## Repository Map

Only list non-obvious areas that affect implementation decisions.

- `[path]`: [purpose / ownership / special rule]
- `[path]`: [purpose / ownership / special rule]
- Generated code: [paths; do not edit manually unless instructed]
- Vendored/external code: [paths; do not edit]
- Test fixtures: [paths; update only with intent]

For large monorepos, add nested `AGENTS.md` files inside subprojects with different commands or rules.

## Commands

Fill these with real commands. Remove commands that do not exist.

| Purpose | Command |
|---|---|
| Install dependencies | `pip install -e ".[dev]"` |
| Run app locally | `python -m ficsit` |
| Format | `ruff format .` |
| Lint | `ruff check .` |
| Type check | N/A (Python dynamic typing) |
| Unit tests | `pytest tests/ -v` |
| Integration tests | `pytest tests/ -v -m integration` |
| E2E tests | N/A (manual testing) |
| Build | `python -m build` |

If a command fails, report the exact command and the relevant failure. Do not silently skip required checks.

## Implementation Standards

- Use the simplest design that satisfies the current requirement.
- Reuse existing utilities before adding new abstractions.
- Add abstractions only when they remove real duplication or clarify ownership.
- Keep functions/modules cohesive and testable.
- Preserve backwards compatibility unless explicitly asked otherwise.
- Handle errors deliberately; do not swallow exceptions without a documented reason.
- Avoid global mutable state unless this repository already uses it safely.

## Testing Standards

- Add or update tests for behavior changes.
- Prefer focused tests near the changed code.
- Cover edge cases for parsing, permissions, auth, money, time, concurrency, persistence, and external I/O.
- If tests are impractical, explain why and provide the closest verification performed.
- Do not weaken, delete, or skip tests to make a change pass unless explicitly requested.

## Security And Data Safety

- Never print, commit, or expose secrets, tokens, private keys, cookies, or credentials.
- Use environment variables or the repository’s existing secret mechanism.
- Do not add telemetry, network calls, or data collection without explicit approval.
- Treat migrations, destructive operations, and data deletion as high risk.
- Validate inputs at trust boundaries.
- Keep authentication, authorization, and tenant isolation behavior intact.

## Dependencies

- Do not add production dependencies without approval.
- Prefer standard library or existing dependencies.
- If a dependency is necessary, justify why and check license, maintenance, bundle/runtime impact, and security risk.
- Do not upgrade unrelated dependencies.

## Database And Migrations

- Prefer backwards-compatible migrations.
- Do not drop or rewrite data without explicit approval.
- Include rollback or recovery notes when the repository convention requires them.
- Update models, schema types, fixtures, and tests together.

## Frontend Rules

- Follow the existing design system and component patterns.
- Do not introduce a new UI framework or styling system unless requested.
- Verify responsive behavior for user-facing changes.
- Preserve accessibility: labels, keyboard access, focus states, contrast, and semantic HTML.
- Avoid layout shifts and text overflow.

## API Rules

- Preserve existing API contracts unless the task requires a breaking change.
- Update contract docs/schemas/types when behavior changes.
- Add tests for status codes, validation, auth, and backwards compatibility.
- Do not invent undocumented request or response fields.

## Git And Review Discipline

- Do not run destructive git commands unless explicitly requested.
- Do not amend, rebase, reset, force-push, or discard changes without approval.
- Before finishing, review the diff for correctness, unintended edits, secrets, debug code, and missing tests.
- If asked for a code review, do not edit files; report findings first with file and line references.

## Definition Of Done

A task is done only when:
- The requested behavior is implemented.
- Relevant tests/checks were run, or skipped with a clear reason.
- The diff was self-reviewed.
- Documentation or examples were updated when behavior changed.
- Remaining risks, assumptions, and follow-up work are reported.

## Final Response Format

Include:
- What changed.
- Tests/checks run.
- Any checks not run and why.
- Any risks or assumptions.

Keep the final response concise and factual.