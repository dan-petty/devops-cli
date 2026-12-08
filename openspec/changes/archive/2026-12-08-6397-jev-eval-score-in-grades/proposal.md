# Proposal: #6397

## Why
`devops roadmap eval grades` shows a `jev` row and grade from Loki result lines, but shows no evaluation score from `devops roadmap eval jev`. Meanwhile `devops roadmap eval jev` prints a comparison and persists no score record, so operators cannot see the last offline Jev comparison score alongside the workflow's grade.

## What Changes
- Compute the single `[0, 1]` Jev comparison score as the mean of the duplicate agreement ratio and the mean four-field label agreement ratio.
- Append one JSON Lines score record (`date`, `model`, `score`) to `.data/roadmap/jev_eval_scores.jsonl` after each completed comparison run of `devops roadmap eval jev` (skipping `--dry-run` and `--from-shadow`). On write failure, print the comparison, print an error message, and exit `1`.
- Load the latest stored score record in `grade_report` onto `WorkflowGrade.jev_score` for the `jev` row and display a `Score` column beside `Grade` in `render_grade_report` (`0.xx` when recorded, `none` on the `jev` row when empty, `-` on other workflows).

## Capabilities
- `jev-eval`: Jev evaluation score calculation and JSON Lines score record persistence.
- `job-grade-report`: Displaying the latest Jev evaluation score column beside the `jev` grade.

## Impact
- `src/devops_cli/roadmap/jev_eval.py`, `src/devops_cli/commands/roadmap_eval_jev.py`, `src/devops_cli/roadmap/job_grade_report.py`, `src/devops_cli/lang/en/messages.py`, `src/devops_cli/config/constants.py`.

## Feasibility
Confirmed against `src/devops_cli/roadmap/jev_eval.py`, `src/devops_cli/commands/roadmap_eval_jev.py`, and `src/devops_cli/roadmap/job_grade_report.py` (`WorkflowGrade` and `render_grade_report`). `resolve_data_path(load_settings().data.dir)` honors `DEVOPS_CLI_DATA_DIR` across tests and live runs.

## Existing Tool Considered
Alternatives check evaluated `mlflow/mlflow` (Apache-2.0) and recorded `partly`: MLflow needs a tracking server and cannot compute the two-ratio score or render the `jev` grade column. Keeping a small append-only JSON Lines store under `.data/` takes ~70 lines of Python (~3k tokens, ~2 hours) and matches existing JSON Lines stores in `.data/`.
