# Design: Remove the prompt sentence test check from stage

## Context

Issue #7246 removes the stage check rule (#3347) that forces every `roadmap_stage_*.md` edit to list and verify `tests/roadmap/stage/test_roadmap_stage_prompt_rules.py`. Contract tests that compare prompts against source-code limits, keys, and rules stay intact.

## Decisions

1. **Replay, eval run, or contract test replaces the sentence-test requirement**:
   - Chosen: Update `roadmap_stage_change.md` and `roadmap_stage_split.md` to name `devops roadmap eval` (replay or bounded live run) or a contract test against source-code values, and remove `_prompt_rule_problems` from `stage_change.py` plus its message `stage_problem_prompt_rule` from `messages.py`.
   - Rejected: Prompt sentence tests (#7243), adopting external tooling such as `promptfoo` (`devops roadmap eval` already runs offline replay), or adding a new mandatory refusal on prompt changes.
2. **Scope the spec change to `roadmap-stage/self-rules`**:
   - Chosen: Remove the three prompt-rule requirements from `roadmap-stage/self-rules` and add requirements for accepting prompt changes without sentence tests, removing the `PROMPT_RULE_TEST` constants, and updating the two planner prompts; broader spec audits remain deferred to #7564.
   - Rejected: Auditing every other living spec in this pull request (scope deferred in refinement).
