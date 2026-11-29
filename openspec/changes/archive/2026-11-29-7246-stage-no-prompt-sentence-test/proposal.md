# Proposal: Remove the prompt sentence test check from stage

## Issue

Closes #7246.

## Why

The stage proposal check refuses any plan that modifies `src/devops_cli/ai/tasks/roadmap_stage_*.md` unless the plan cites and verifies `tests/roadmap/stage/test_roadmap_stage_prompt_rules.py`. That rule reinforces prompt sentence tests that break on routine prose edits (#7243).

## What Changes

- Remove `PROMPT_PREFIX`, `PROMPT_SUFFIX`, `PROMPT_RULE_TEST`, `_LEGACY_PROMPT_RULE_TEST`, `_prompt_rule_test_cited`, and `_prompt_rule_problems` from `src/devops_cli/roadmap/stage/stage_change.py`.
- Remove `stage_problem_prompt_rule` from `src/devops_cli/lang/en/messages.py`.
- Replace the sentence-test instruction in `src/devops_cli/ai/tasks/roadmap_stage_change.md` and `src/devops_cli/ai/tasks/roadmap_stage_split.md` with replay, evaluation, or contract-test proof guidance.
- Update `openspec/specs/roadmap-stage/self-rules/spec.md` and replace the old refusal tests in `tests/roadmap/stage/test_roadmap_stage_content.py`.

## Capabilities

### Modified Capabilities

- `roadmap-stage/self-rules`: Stage proposal validation no longer requires listing or verifying `tests/roadmap/stage/test_roadmap_stage_prompt_rules.py`, and planner prompts instruct using `devops roadmap eval` or contract tests instead.

## Impact

- `src/devops_cli/roadmap/stage/stage_change.py`
- `src/devops_cli/lang/en/messages.py`
- `src/devops_cli/ai/tasks/roadmap_stage_change.md`
- `src/devops_cli/ai/tasks/roadmap_stage_split.md`
- `tests/roadmap/stage/test_roadmap_stage_content.py`
- `openspec/specs/roadmap-stage/self-rules/spec.md`
