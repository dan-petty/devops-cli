# Tasks

## 1. Read the runs of one event with no branch filter

Kind: behavior. Reads: `src/devops_cli/github/client.py`, `tests/github/test_ci_job_time.py`. Changes: `src/devops_cli/github/client.py`, `tests/github/test_ci_job_time.py`.

- [x] 1.1 Write the failing test `test_the_runs_of_an_event_are_listed_with_no_branch_parameter` in `tests/github/test_ci_job_time.py`: it routes a listing whose URL holds `event=pull_request` and no `branch`, calls `get_run_times_of_jobs` with that event and an empty branch, and asserts that `github_api.requested` holds that URL. It also asserts that a call with no event still asks for `event=push` with the branch
  - Verification: `$ uv run devops ci test tests/github/test_ci_job_time.py` fails on the base
- [x] 1.2 In `src/devops_cli/github/client.py`, give `get_run_times_of_jobs` and `get_job_run_times` a keyword `event` with the default `push`. Build the query from `event`, and add the `branch` key only when the branch is not empty. Update the docstrings: they say `push` runs today
  - Verification: `$ uv run devops ci test tests/github/test_ci_job_time.py` passes

## 2. Check the DevContainer Image job and its alarm

Kind: behavior. Reads: `src/devops_cli/ci/job_time.py`, `src/devops_cli/commands/ci.py`, `tests/github/test_ci_job_time.py`, `tests/commands/test_ci.py`. Changes: `src/devops_cli/ci/job_time.py`, `src/devops_cli/commands/ci.py`, `src/devops_cli/lang/en/messages.py`, `tests/github/test_ci_job_time.py`.
Adds: `run_scope`, `_DEVCONTAINER_WORKFLOW_FILE`, `_DEVCONTAINER_JOB_NAME`

- [x] 2.1 Write the failing tests in `tests/github/test_ci_job_time.py`: `test_the_devcontainer_image_job_of_the_issue_averages_416_8_seconds` routes the 10 runs of the issue (456, 441, 423, 334, 487, 405, 424, 423, 437, 338 s) with `event=pull_request` and no branch, and asserts the output holds `DevContainer Image`, 10 runs and a mean of 417 s with exit 1. `test_a_devcontainer_image_mean_over_the_limit_files_one_p0_issue` asserts one issue request with `priority/p0-critical` that names `DevContainer Image`. `test_a_devcontainer_image_mean_of_360_seconds_files_no_issue` asserts no issue request. Update `test_the_default_checks_hold_the_test_job_and_the_six_release_image_jobs` to expect eight checks, the last with event `pull_request` and no branch
  - Verification: `$ uv run devops ci test tests/github/test_ci_job_time.py` fails on the base
- [x] 2.2 In `src/devops_cli/ci/job_time.py`, add the field `event` with the default `push` to `JobTimeCheck`. Add constants for the workflow `devcontainer-image.yml` and the job `DevContainer Image`, and add one check with the event `pull_request`, an empty branch, 10 runs and `CONST_CI_JOB_TIME_LIMIT_SECONDS`. Add `run_scope`, which gives the branch, or the event when the branch is empty. Group the reads in `job_time_reads` by workflow, event, branch and count. Pass the event in `check_job_times`. Use `run_scope` in the alarm marker, the alarm text and the title of the report, and name its placeholder `scope` in `src/devops_cli/lang/en/messages.py`. In `src/devops_cli/commands/ci.py`, use `run_scope` in `_print_job_time_report` and `_render_job_time_plan`, and show the event in the listed request
  - Verification: `$ uv run devops ci test tests/github/test_ci_job_time.py` passes

## 3. Say in the workflows and the documents that the check reads the job

Kind: other. Reads: `.github/workflows/devcontainer-image.yml`, `.github/workflows/ci.yml`, `docs/TESTING.md`. Changes: `.github/workflows/devcontainer-image.yml`, `.github/workflows/ci.yml`, `docs/TESTING.md`, `src/devops_cli/lang/en/help.py`, `docs/CLI_REFERENCE.md`, `docs/commands/ci.md`.

- [x] 3.1 In `.github/workflows/devcontainer-image.yml`, edit the comment above `timeout-minutes` of the job `devcontainer`: add one sentence that says `devops ci job-time` reads the job over its last 10 pull request runs and files a P0 issue over 360 s (#7970). Change no key of the workflow
  - Verification: `$ uv run devops ci --check --only actionlint,zizmor` passes
- [x] 3.2 Say the new check in the help of `devops ci job-time` in `src/devops_cli/lang/en/help.py`, in `docs/TESTING.md` (Run time), and in the comment and the step name of the job `job-time` of `.github/workflows/ci.yml`. Generate `docs/CLI_REFERENCE.md` and `docs/commands/ci.md` again
  - Verification: `$ uv run devops ci --check --only docs,actionlint,zizmor` passes

## Criteria

- Pending person: The job `DevContainer Image` averages at most 360 s over 10 successful pull request runs., Only live pull request runs show the mean, and the cut of the build time is the separate issue #7984. This change adds the alarm that records the breach.
- Group 3: `uv run devops ci --check --only actionlint,zizmor` passes.

## Workflow follow-up

- Pending a person: review the diff in tuicr (tuicr -r <base>..HEAD).
