# Proposal: #12265

## Why

The line "Evals & quality" of the weekly project review says "OK" while a job has a grade below 60. It names the first three graded jobs only. In the week 2026-W50 the one job below 60 is the fourth, so the line does not name it. When each job has too few attempts and the week has a signal coverage, the line is "Not known" and gives no reason.

## What Changes

- The line names the jobs below 60 first and has the state "Warn", as for an intervention with the result "worse".
- The line says that no job had enough attempts for a grade whenever no job has one.
- The change fits one pull request.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `roadmap-project-review-page`: the state and the text of the quality line.

## Impact

- Changed: `src/devops_cli/roadmap/project_review/summaries.py` and its test.
- No new dependency, setting, token or network access.
