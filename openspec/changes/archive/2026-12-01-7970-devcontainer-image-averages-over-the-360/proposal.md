# Proposal

## Why

The job `DevContainer Image` averages 417 s over its last 10 pull request runs, over the 360 s limit of AGENTS.md rule 5, and `devops ci job-time` does not read it, so no alarm files a P0 issue for #7970.

## What Changes

- Add an `event` keyword to the read of job times in `src/devops_cli/github/client.py:def get_run_times_of_jobs`: the listing asks for the event of the check and sends no `branch` parameter when the branch is empty.
- Add an `event` field to `src/devops_cli/ci/job_time.py:class JobTimeCheck`, with the default `push`, and add the check of the job `DevContainer Image` of `devcontainer-image.yml` over 10 `pull_request` runs with no branch.
- Group the reads by workflow, event, branch and count, and name the scope of a pull request check in the report, the alarm title and the alarm marker.
- Edit the comment of the job in `.github/workflows/devcontainer-image.yml` so that it says `devops ci job-time` reads the job.
- Say the new check and its scope in the help and the messages of `devops ci job-time`, in the generated command pages, in `docs/TESTING.md` (Run time), and in the comment and the step name of the job `job-time` of `.github/workflows/ci.yml`.
- Spec delta: modify four requirements of `ci-job-time` and add three that hold the new check, its alarm and its scope. The cut of the build time stays in #7984.
- The change fits one pull request.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `ci-job-time`: The DevContainer Image job of its pull request runs is checked, The DevContainer Image alarm files one P0 issue over the limit, A check with no branch is named by its event, The mean time of the test job over its last runs is checked, The conclusion of the job counts, not the conclusion of the run, Only the wanted runs are read, A mean over the limit has one P0 issue

## Impact

- Code: `src/devops_cli/github/client.py`, `src/devops_cli/ci/job_time.py`, `src/devops_cli/commands/ci.py`, `src/devops_cli/lang/en/help.py`, `src/devops_cli/lang/en/messages.py`, `.github/workflows/devcontainer-image.yml`, `.github/workflows/ci.yml`
- Documents: `docs/TESTING.md`, `docs/CLI_REFERENCE.md`, `docs/commands/ci.md`
- Tests: `tests/github/test_ci_job_time.py`

## Feasibility

- Probe line, word for word: `The path `.github/workflows/devcontainer-image.yml` is a file of the staging commit.` The probe also says: `The path `tests/github/test_ci_job_time.py` is a file of the staging commit.`
- Probe line, word for word: `Not probed, the bound of 10 commands is reached: `started_at`, `completed_at`, `branch`, `partly`, `github_actions_exporter`, `event`, `pull_request`, `push``. So the plan counts no set from those identifiers, and the first check of the implementation reads the code that uses them.
- `read_file` of `.github/workflows/devcontainer-image.yml` lines 44 to 56 shows `.github/workflows/devcontainer-image.yml:49:` `name: DevContainer Image` and `.github/workflows/devcontainer-image.yml:56:` `timeout-minutes: 20`. The staged context of the same file shows the triggers `pull_request`, `schedule` and `workflow_dispatch` and no `push` trigger, so a read of push runs is always short.
- `search_code` of `def get_run_times_of_jobs` in `src/devops_cli/github/client.py` finds `src/devops_cli/github/client.py:def get_run_times_of_jobs` at line 817. The staged context of the earlier plan run reads that it fixes `event` to `push`; the implementation step reads the function again before it changes it.
- `search_code` of `check.branch` in `src/devops_cli/commands/ci.py` finds `src/devops_cli/commands/ci.py:2911:` `_print_job_time_report(report, workflow=check.workflow, branch=check.branch)` and line 2914, which passes `branch=check.branch` too. `search_code` of `def job_time` finds `src/devops_cli/commands/ci.py:def job_time` at line 2860. Each user of the branch of a check must show the event when the branch is empty.
- The staged context holds the requirement `The mean time of the test job over its last runs is checked` and the requirement `The conclusion of the job counts, not the conclusion of the run` of `ci-job-time`. Both name `push` runs, so the plan modifies both.
- Constants, as the staged context of the earlier plan run read them: `CONST_CI_TEST_BUDGET_SECONDS` = 300, `CONST_CI_TEST_BUDGET_TOLERANCE_SECONDS` = 60 and `CONST_CI_JOB_TIME_LIMIT_SECONDS` as their sum, 360. The plan reuses the sum and gives no new name to a bound. The alarm label is `priority/p0-critical` in `_ALARM_LABELS`, not the name `priority/P0` of the refine block. Both are not checked again in this run.
- The 10 job times of the issue are 456, 441, 423, 334, 487, 405, 424, 423, 437 and 338 s. They sum to 4168 s, so the mean is 416.8 s, over 360 s. This is arithmetic on the issue text, not a tool answer.
- Preconditions of calls: `get_github_session().client` needs a client of a service (GitHub). The tests use the `github_api` fake, which needs no network. `uv run devops ci job-time --repo dan-petty/devops-cli` needs a network and a client of GitHub, and only a person runs it after the merge.
- Programs: the verify commands use `uv run devops ci test` and `uv run devops ci --check --only actionlint,zizmor`. `devops`, `actionlint` and `zizmor` are in the runner image tools. No program is `NOT_IN_RUNNER`, and the pod setting `readOnlyRootFilesystem: true` does not apply to them.
- Not checked: the live run of the job-time check on main after the merge, the live mean of the job, and the state of #7984. The first check of the implementation is `uv run devops ci test tests/github/test_ci_job_time.py`.

## Existing Tool Considered

The open tool `cpanato/github_actions_exporter` (Apache-2.0) covers per-job duration metrics, but it files no issue and needs a webhook endpoint and a Prometheus stack. The change reuses the existing `devops ci job-time` check. Cost: about 60k tokens and 2 hours for one field, one check entry and five test cases. It deletes no internal code.

## Dependencies

None.
