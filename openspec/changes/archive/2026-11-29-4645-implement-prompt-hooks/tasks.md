# Tasks

## 1. Behavior

- [x] 1.1 Write failing tests for trusted hook IDs, no-hooks wording, missing binary omission, and base-commit isolation
  - Verification: `DEVOPS_CLI_CONFIG=config.example.yaml .venv/bin/pytest -q tests/roadmap/implement/test_roadmap_implement_prompt.py`
- [x] 1.2 Implement `hook_ids`, `hooks_sentence`, `step_checks`, `step_instructions(hooks, preset)`, and `roadmap_implement_step.md` Jinja placeholders
  - Verification: `DEVOPS_CLI_CONFIG=config.example.yaml .venv/bin/pytest -q tests/roadmap/implement/test_roadmap_implement_prompt.py tests/ai/test_ai_task_loader.py`

## 2. Verification

- [x] 2.1 Validate implement prompt rules, hook tests, and static CI gates
  - Verification: `DEVOPS_CLI_CONFIG=config.example.yaml uv run devops ci --only lint,format,typecheck,docs,openspec,constructs,startup-imports`
