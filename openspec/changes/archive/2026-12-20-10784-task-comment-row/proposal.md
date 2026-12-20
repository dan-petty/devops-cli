# Proposal: #10784

## Why
The `task` comment job reused the row `refine` in `comment_registry.py`. A refused task comment repeat counted as a refine count, so the refine rate and the task rate looked the same.

## What Changes
The registry row of the `task` job is now `task`, a value of `ServiceRow`. The series test allows 13 rows.

## Capabilities
New capability `task-comment-row`.

## Impact
One new value of the label `row` on `devops_cli_roadmap_comment_repeats_refused_total`. The counter has 13 series, far under the budget of 2,500.

## Feasibility
`ServiceRow.TASK` exists. `COMMENT_JOBS` gave 13 distinct rows with the change and 12 before it.

## Existing Tool Considered
None. The change edits the registry of the project.
