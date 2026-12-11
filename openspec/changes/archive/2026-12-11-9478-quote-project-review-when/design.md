# Design: #9478

## Context
Argo Workflows performs textual substitution of `{{workflow.parameters.window}}` before parsing the `when` expression. An unquoted empty string produces ` == ''` and ` != ''`, which the expression parser rejects.

## Goals / Non-Goals
- **Goals**: Quote `{{workflow.parameters.window}}` in `run-due` and `run-version` `when` expressions and cover both with a unit test.
- **Non-Goals**: Changing the schedule, parameters, or container arguments of `project-review`.

## Decisions
- Use single quotes inside the double-quoted YAML scalar (`"'{{workflow.parameters.window}}' == ''"` and `"'{{workflow.parameters.window}}' != ''"`) so empty `window` evaluates cleanly to `'' == ''` and `'' != ''`.

## Risks / Trade-offs
- None; non-empty windows (such as `2026-W47` or `v0.333.0`) contain no single quotes and evaluate as `'2026-W47' != ''`.
