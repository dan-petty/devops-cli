# Proposal: #5176

## Why
The result line of a roadmap job holds no `model`, `route`, `models`, `input_tokens_p50`, or `input_tokens_max` field, and `roadmap/job_result.py` replaces any model or route name that holds `:` or `/` with `other`. In addition, `record_run_spend` reports a multi-reply agent run as one request total, hiding the per-request prompt size. `devops roadmap eval grades` therefore cannot join workflow grades with the served model, the route, and the input-token context size to identify local or frontier candidates.

## What Changes
- **Result line fields (`src/devops_cli/roadmap/job_result.py`, `src/devops_cli/ai/spend/ledger.py`, `src/devops_cli/roadmap/agent_run.py`, `src/devops_cli/roadmap/phases/agent.py`, `src/devops_cli/roadmap/implement/`)**:
  - Preserve served model and gateway route names containing `:` or `/` (up to 128 characters, without spaces or `=`) in `model=` and `route=`.
  - Track per-request served model, route, and `input_tokens` inside `AttemptContext` and `AgentReport` / `implement` records to emit `model`, `route`, `models`, `input_tokens_p50`, and `input_tokens_max`.
  - Report each model reply's request count and prompt size in `record_run_spend` rather than collapsing an implement run into one request.
- **Per-model report & tier recommendations (`src/devops_cli/roadmap/job_grade_report.py`, `src/devops_cli/commands/roadmap_eval_grades.py`)**:
  - Add `--by-model` to `devops roadmap eval grades`.
  - Group per-model metrics by `(job, model, route)` with `n`, ratio `p`, Wilson 95% interval (from `statsmodels`), first-pass ratio, median and p90 of `input_tokens_max`, seconds per success, and cost per success.
  - Determine `hosted` from the route name and `context_window` from `ai.for_task(task).context_window`.
  - Emit tier recommendations (`local candidate`, `frontier candidate`, or `frontier candidate, held by the owner` for `claude-sonnet-5-5` under the 2026-11-11 hold) with full evidence in both text and `--format json`.

## Capabilities
- `roadmap-job-grades`: Per-model result line fields, per-request input token distribution, `--by-model` report rows, and local/frontier tier recommendations with owner-hold handling.

## Impact
- Operators and automated workflows gain per-model grade, context-size, and tier-candidate visibility in `devops roadmap eval grades --by-model` and `--format json`.
- Existing callers without model requests continue logging unchanged result lines; non-`--by-model` grade queries stay unchanged.

## Feasibility
- Confirmed dependencies `#5165` and `#5168` are closed.
- Confirmed `AttemptContext` (`src/devops_cli/roadmap/job_result.py`), `track_request_spend` (`src/devops_cli/ai/spend/ledger.py`), `record_run_spend` (`src/devops_cli/roadmap/agent_run.py`), `ToolStats`/`implement_submit` (`src/devops_cli/roadmap/implement/`), and `job_grade_report.py` are present and active.

## Existing Tool Considered
- Considered `promptfoo/promptfoo` (MIT). It does not read roadmap job result lines, compute Wilson confidence intervals, or apply project local/frontier tier and owner-hold rules. Building in `roadmap/job_grade_report.py` reuses locked `statsmodels` and existing LogQL pipelines (~300k tokens / ~7h ceiling).
