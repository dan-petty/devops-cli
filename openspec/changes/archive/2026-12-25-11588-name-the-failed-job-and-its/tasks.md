# Tasks

## 1. Read the failed log of a check link

Kind: refactor. Changes: `src/devops_cli/github/run_view.py`, `src/devops_cli/roadmap/implement/implement_pull.py`.

- [x] 1.1 Move the part of `failed_log` that reads a check link to `view_failed_job` in `src/devops_cli/github/run_view.py`, with a time limit and with the return code of the read. `failed_log` calls it and keeps its behavior.
  - Verification: `$ uv run pytest -n 2 tests/commands/test_gh_cmd.py tests/roadmap/steps/test_roadmap_step_fix_checks.py`

## 2. Name the failed jobs, steps and error lines in the incident

Kind: behavior. Changes: `src/devops_cli/roadmap/incident.py`, `src/devops_cli/config/constants.py`, `tests/roadmap/test_roadmap_incident.py`, `tests/roadmap/test_roadmap_limit_classes.py`.

- [x] 2.1 Write the tests in `tests/roadmap/test_roadmap_incident.py`: a gate with a failed child job, the last 10 masked lines in a safe fence, a log that GitHub does not give, a log with no error, a check of another app, 7 failed jobs, an open incident that costs no read, and the refine input.
  - Verification: `$ uv run pytest -n 2 tests/roadmap/test_roadmap_incident.py`
- [x] 2.2 Add `IncidentSignal.evidence`, `_failed_checks_evidence` and its helpers, and give the body to `raise_incident_alarm` as a function. Add the 4 limits to `constants.py` and to `LIMITS`.
  - Verification: `$ uv run pytest -n 2 tests/roadmap/test_roadmap_incident.py tests/roadmap/test_roadmap_limit_classes.py`
  - Verification: `$ uv run mypy src/devops_cli/roadmap/incident.py src/devops_cli/github/run_view.py`

## 3. Integration checks

Kind: other. Changes: none.

- [x] 3.1 Run `_failed_checks_evidence` on the commit of the example in the issue. The evidence names the job `K8s / Validate`, the step `Run kubeconform` and 3 lines with `failed downloading schema`.
- [x] 3.2 Run the strict validation of the specifications.
  - Verification: `$ openspec validate --specs --strict`

## Workflow follow-up

- Pending an agent: after the release, read the body of the next incident of the trigger `red_required_check` and post on #11588 if it names the cause.
