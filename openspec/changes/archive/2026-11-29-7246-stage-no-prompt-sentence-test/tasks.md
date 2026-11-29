# Tasks: Remove the prompt sentence test check from stage

- [x] Replace the old prompt-rule refusal tests in `tests/roadmap/stage/test_roadmap_stage_content.py` with tests asserting acceptance without `PROMPT_RULE_TEST` and removal of the constants, and confirm they fail on base.
- [x] Remove `PROMPT_PREFIX`, `PROMPT_SUFFIX`, `PROMPT_RULE_TEST`, `_LEGACY_PROMPT_RULE_TEST`, `_prompt_rule_test_cited`, and `_prompt_rule_problems` from `src/devops_cli/roadmap/stage/stage_change.py`, and remove `stage_problem_prompt_rule` from `src/devops_cli/lang/en/messages.py`.
- [x] Replace the prompt-rule instruction in `src/devops_cli/ai/tasks/roadmap_stage_change.md` and `src/devops_cli/ai/tasks/roadmap_stage_split.md` with replay, evaluation, or contract-test guidance.
- [x] Run `tests/roadmap/stage/`, `devops ci docs`, `devops ci --check --only openspec,docs`, and `devops ci fail-to-pass --base origin/main`.
