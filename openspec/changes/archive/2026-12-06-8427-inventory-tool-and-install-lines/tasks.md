# Tasks

## 1. Behavior

- [x] 1.1 Add failing tests for tool constant filtering, line continuations, and version specifiers
  - Verification: `uv run pytest -n 0 -q tests/roadmap/test_roadmap_alternatives_project_facts.py` (6 failed before fix)
- [x] 1.2 Filter constants to `BIN_*`/`*_COMMAND`, join continued install lines, and cut version specifiers
  - Verification: `uv run pytest -n 0 -q tests/roadmap/test_roadmap_alternatives_project_facts.py tests/roadmap/test_roadmap_alternatives.py tests/roadmap/references/test_reference_step.py`

## 2. Verification

- [x] 2.1 Validate OpenSpec archive and run `make lint`
  - Verification: `uv run devops openspec validate --all --strict && make lint`
