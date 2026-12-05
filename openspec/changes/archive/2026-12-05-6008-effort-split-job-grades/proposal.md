# Proposal: #6008

## Why
The `stage` and `implement` result lines (`roadmap job result: ...`) carry no item effort, so `devops roadmap eval grades` cannot split job success ratios by item effort (`low`, `medium`, `high`, or `none`). Reading item labels at report time can differ from the labels at the attempt, and Loki keeps result lines for about 4.5 days.

## What Changes
- Emit `effort=<low|medium|high|none>` immediately after `first_pass=` on every `stage` and `implement` result line, read from the item at the time of the attempt.
- Add an optional `EffortQueryKind.COUNTS` (`--by effort`) LogQL query and `EffortGrade` breakdown (`workflows[].efforts`) in `devops roadmap eval grades`, counting lines without an `effort=` field as `none`.
- Print an effort table after the workflow summary only when `--by effort` is passed, leaving the workflow row grade, attempts, and ratio unchanged.
- Update `docs/roadmap/job-success.md` to document `effort=` and `--by effort`.

## Capabilities
- `roadmap-job-grades`: Record `effort=` on `stage` and `implement` result lines and report per-effort attempts, successes, `p`, and Wilson 95% intervals under `--by effort`.

## Impact
- `src/devops_cli/roadmap/job_result.py` and `stage` / `implement` / `watch_row` result callers
- `src/devops_cli/roadmap/job_grade_report.py` and `src/devops_cli/commands/roadmap_eval_grades.py`
- `src/devops_cli/lang/en/help.py` and `src/devops_cli/lang/en/messages.py`
- `docs/roadmap/job-success.md`

## Feasibility
Verified against `origin/main`: `Item.effort` already holds the item's `Effort` value (`Low`, `Medium`, `High`, or `None`), `log_job_result` writes `first_pass=` in the fixed prefix, and dependency `#6521` is closed. `roadmap_eval_grades.py` currently has `--by-model` (`by_model`) and no `--by` option.

## Existing Tool Considered
The repository already uses `statsmodels` (`statsmodels.stats.proportion.proportion_confint`) via `measure_grade()` for Wilson 95% intervals. It does not emit `effort=` fields on log lines, plan LogQL queries, or implement the CLI `--by effort` option, so those parts are added here (estimated cost: ~60k–80k tokens, ~1 day).
