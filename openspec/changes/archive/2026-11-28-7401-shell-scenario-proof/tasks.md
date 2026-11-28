# Tasks

## 1. Behavior

- [x] 1.1 Add failing tests for `zsh`, `bash`, `sh`, `git grep`, bare shell words, and two-scenario live shell checks
  - Verification: `$ uv run devops ci test tests/roadmap/stage/test_roadmap_stage_scenario_evidence.py`
- [x] 1.2 Add `zsh`, `bash`, and `sh` to `_SCENARIO_COMMAND_WORDS` in `src/devops_cli/roadmap/stage/stage_change.py`
  - Verification: `$ uv run devops ci test tests/roadmap/stage/test_roadmap_stage_scenario_evidence.py`

## 2. Documents

- [x] 2.1 Update `roadmap-stage/spec-delta` requirement with live shell check and bare shell word scenarios
  - Verification: `$ uv run devops openspec check`
