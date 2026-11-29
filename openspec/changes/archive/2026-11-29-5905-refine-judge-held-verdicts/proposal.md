# Proposal: #5905

## Why
`refine_judge` currently scores every refusal as a failure because `docs/roadmap/job-success.md` lists only `approved` as its intended result, even though refusing a bad refine proposal is correct behavior.

## What Changes
- Record `body_hash` of the reviewed proposal on every `refine_judge` result line.
- Resolve each `refine_judge` verdict in the report window to `held`, `not_held`, or `open` from later Loki result lines and GitHub `status/planned` / `status/new` issue timeline label events, with no model call.
- Score the `refine_judge` success ratio from held vs closed (`held + not_held`) verdicts while leaving `open` verdicts out of the ratio and keeping total attempts for the 30-attempt minimum.
- Expose and render `approved=N` and `refused=M` counts on the `refine_judge` workflow row.
- Update `docs/roadmap/job-success.md` so the `refine_judge` row names verdicts that hold.

## Capabilities
- `roadmap-job-grades`: grade `refine_judge` by verdicts that hold, exclude open verdicts from the ratio, and surface approval/refusal counts.

## Impact
- Modified: `src/devops_cli/roadmap/refine/refine_judge.py`, `src/devops_cli/roadmap/job_grade.py`, `src/devops_cli/roadmap/job_grade_report.py`, `src/devops_cli/lang/en/messages.py`, `docs/roadmap/job-success.md`.
- Added: `src/devops_cli/roadmap/judge_verdict.py`, `tests/roadmap/test_judge_verdict.py`.

## Feasibility
Confirmed against `src/devops_cli/roadmap/refine/refine_judge.py`, `src/devops_cli/roadmap/job_grade_report.py`, `src/devops_cli/roadmap/pr_verdict.py`, and `docs/roadmap/job-success.md`.

## Existing Tool Considered
None found (#5905 alternatives verdict `none`). Generic LLM eval tools (`promptfoo`, Inspect) do not join roadmap job result lines with GitHub label timeline events; estimated build cost is ~50,000 tokens and ~2 days, ~8,000 tokens/month maintenance.
