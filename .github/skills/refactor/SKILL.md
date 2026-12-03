---
name: refactor
description: Behavior-preserving cleanup of code touched by the current task, after tests are green. Use on request, not on every change.
---

# Refactor

Scope: only files changed by the current task. No behavior change, no new feature, keep the PR short.

1. Tests must be green first; run them again after each step.
2. Look for: duplication, unclear names, overlong functions, comments that restate code.
3. Respect layers: `domain` ← `application` ← `adapters`/`entrypoints` (`tests/architecture/` enforces it). No third-party import in `domain`.
4. Keep output deterministic (sorted keys/nodes, no timestamps).
5. Finish with `uv run pytest && uv run ruff check . && uv run ruff format --check . && uv run mypy`.
6. Larger refactors: propose a new T-number instead of doing it here.
