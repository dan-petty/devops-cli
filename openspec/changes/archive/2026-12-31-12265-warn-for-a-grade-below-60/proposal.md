# Proposal: #12265

## Why

The line "Evals & quality" of the weekly project review says "OK" while a job has a grade below 60. It names the first three graded jobs only. In the week 2026-W50 the one job below 60 is the fourth, so the line does not name it. When no job has a grade, the line gives no reason, and one better intervention is enough for "OK" (#12265).

## What Changes

- The line names the jobs below 60 first and has the state "Warn", as for an intervention with the result "worse".
- When no job has a grade, the line is not "OK". It says if each job had too few attempts or if there is no reading of the grades. A review with no self-improvement data keeps its sentence on the tool calls, and good tool calls alone give no "OK".
- The change fits one pull request.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `roadmap-project-review-page`: the state and the text of the quality line.

## Impact

- Changed: `src/devops_cli/roadmap/project_review/summaries.py` and its test.
- No new dependency, setting, token or network access.

## Feasibility

**Premise verdict:** holds

- The stored review of 2026-W50 gives "OK" with the jobs `stage 90.0`, `implement 60.0` and `refine 60.0`. Its fourth graded job is `refine_judge` with `<60`.
- A review with one better intervention and no graded job gives "OK".

## Existing Tool Considered

This is a fault of the project code. No tool applies.
