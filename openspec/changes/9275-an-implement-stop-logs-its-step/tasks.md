# Tasks

## 1. The Job line of a stop (behavior)

Kind: behavior. Reads: `src/devops_cli/roadmap/implement/implement_report.py`, `src/devops_cli/roadmap/implement/implement_phases.py`. Changes: `src/devops_cli/roadmap/implement/implement_report.py`, `src/devops_cli/roadmap/implement/implement_phases.py`, `src/devops_cli/roadmap/stores/store.py`, `src/devops_cli/lang/en/messages.py`, `src/devops_cli/config/constants.py`, `tests/roadmap/implement/test_roadmap_implement_phases.py`.

- [x] 1.1 Write the failing tests: `RunReport.stop` with a secret, a second line and a long reason, and a `PublishRefusedError` through the publish handler.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/implement/test_roadmap_implement_phases.py -q`
- [x] 1.2 `ImplementStep`, `StopFacts.error`, `_error_stop` sets the error, and `RunReport.stop` writes the new line and the two record keys.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/implement/test_roadmap_implement_phases.py -q`

## 2. The result line of a stop (behavior)

Kind: behavior. Reads: `src/devops_cli/roadmap/implement/implement_submit.py`, `src/devops_cli/roadmap/watch_row.py`. Changes: `src/devops_cli/roadmap/implement/implement_submit.py`, `src/devops_cli/roadmap/watch_row.py`, `src/devops_cli/roadmap/implement/record_clear.py`, `src/devops_cli/roadmap/stop_clear.py`, `src/devops_cli/roadmap/job_result.py`, `tests/roadmap/implement/test_roadmap_implement_job_result.py`, `tests/roadmap/test_roadmap_watch_row.py`.

- [x] 2.1 Write the failing tests: a stop with the step key `pull_request` and an error, a stop that the runner did not record, and a stop of the watch row.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/implement/test_roadmap_implement_job_result.py tests/roadmap/test_roadmap_watch_row.py -q`
- [x] 2.2 The Service and the watch row write `step` and `error` on the `stopped` line, and each clear of the stop clears the two keys.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/implement tests/roadmap/test_roadmap_watch_row.py tests/roadmap/test_roadmap_stop_clear.py -q`

## 3. Documents

- [x] 3.1 The implement row of `JOB_RESULTS` names `step` and `error`, `docs/roadmap/job-success.md` is generated again, and `docs/ROADMAP_WORKFLOW.md` and `docs/roadmap/implement.md` name the new Job line and record keys.
  - Verification: `$ uv run devops docs check`

## Workflow follow-up

- Pending an agent after the release: at least 24 h after the Service and the runner image run the release with the fix, in a 24 h window that holds at least 1 implement stop, run the four Loki queries of the acceptance criteria of #9275 through a port-forward to Loki. Expect a stop count of 1 or more, no value or 0 for the two `!=` queries, and at least 1 series for the `sum by (step)` query. Post the results in one comment on #9275.
- Pending a person: review the diff in tuicr (tuicr -r origin/main..HEAD).
