# Tasks

## 1. Passthrough, refused flags, undo, and REST fallback removal

- [x] 1.1 Write failing unit tests for `pr close` passthrough (and `--dry-run`), `pr ready` passthrough, `--undo` via `mark_draft`, refused `-m`/`--monitor`/`-f`/`--force`, no `--force` hint on refusal, `pr update-branch` rename (`pr update` exits 2), and no REST fallback in `pr create` and `pr edit`.
- [x] 1.2 Update `src/devops_cli/github/pr_plans.py`, `src/devops_cli/roadmap/steps/ready.py`, `src/devops_cli/commands/pr.py`, `src/devops_cli/config/constants.py`, and `src/devops_cli/ai/mcp/server.py` so all tests pass.

## 2. Docs, skills, MCP snapshots, and OpenSpec archive

- [x] 2.1 Update `docs/SDLC.md`, all three `devops-pr-ci` skill copies (`.agents`, `.claude`, `.kilocode`), `src/devops_cli/github/branch_update.py`, `tests/commands/test_pr_update.py`, and MCP snapshots, then regenerate and verify docs.
- [x] 2.2 Validate OpenSpec (`openspec validate --all --strict`), verify no `devops pr update` or `pr ready --force` references remain, and run `ruff`, `mypy --strict`, and affected tests.
