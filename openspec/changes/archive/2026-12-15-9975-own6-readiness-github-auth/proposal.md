# Proposal: #9975

## Why
`_evaluate_command_row` in `src/devops_cli/roadmap/project_review/readiness.py` invokes `devops repos onboard <owner>/<name> --plan` (readiness row OWN-6) with `run_subprocess(..., isolate_env=True)`, dropping `DEVOPS_CLI_SERVICE_GITHUB_APP_PRIVATE_KEY` and other parent credentials inside the `project-review` pod and turning OWN-6 into a false `NOT_MET`.

## What Changes
- Pass `isolate_env=False` in `_evaluate_command_row` (`src/devops_cli/roadmap/project_review/readiness.py`) following `#9956`.
- Add a `popen_answering` test verifying that OWN-6 passes `DEVOPS_CLI_SERVICE_GITHUB_APP_PRIVATE_KEY` to the child `devops repos onboard` process.

## Capabilities
- `roadmap-project-review-readiness`: readiness command row OWN-6 inherits parent credentials.

## Impact
- `src/devops_cli/roadmap/project_review/readiness.py`, `tests/roadmap/project_review/test_readiness.py`.

## Feasibility
Confirmed against `src/devops_cli/roadmap/project_review/readiness.py:966` and commit `96044cce1` (`#9956`).

## Existing Tool Considered
No external tool is needed; passing `isolate_env=False` in the existing `run_subprocess` call takes about 2k tokens and 10 minutes.
