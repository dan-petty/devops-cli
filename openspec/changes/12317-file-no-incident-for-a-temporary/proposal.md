# Proposal: #12317

## Why

The `incident` step files a P0 issue for each required check of `main` that failed, also when a temporary fault outside the repository stopped the job. On 2026-12-31 the image registry did not serve layers of the devtools image. At 16:36 UTC the step filed #12312, #12313 and #12314 for commit `3d07451`, and the stage job then planned a rollback of a correct image pin (#12315). An agent started the failed jobs again, and they passed at 17:32 UTC with no change. `main` was red for about one hour for a fault that no change can fix.

`.github/workflows/rerun-transient.yml` already starts the failed jobs of a run again one time when the log of each failed job shows a temporary cause, but its job takes only a `pull_request` run (`.github/workflows/rerun-transient.yml:34`), and the script of the pinned reusable workflow leaves each run that is not of a pull request. The incident step also files at once: it reads the check runs of the head commit of `main` and returns one signal for each failed required check (`src/devops_cli/roadmap/incident.py:1037`). The token of the incident step holds `actions: read` and no Actions write (`CONST_GITHUB_APP_INCIDENT_TOKEN_PERMISSIONS`, `src/devops_cli/config/constants.py:1870`), so the step cannot start a new attempt itself.

## What Changes

- `.github/workflows/rerun-transient.yml`: the job `Rerun transient` takes a completed `push` run of `main` in its first attempt, and not a `pull_request` run only. The reusable workflow `rerun-transient.yml` of `dan-petty/github-workflows` at the pinned commit `357f4f5` leaves each run that is not of a pull request, so it starts nothing for a `push` run of `main` today. Support for a `push` run of the default branch is dan-petty/github-workflows#379. The job starts the failed jobs of a `push` run of `main` again only when the pin of `.github/workflows/rerun-transient.yml` moves to the release that holds #379. D1 is safe before that change: the script prints its reason and starts nothing. The workflow names no validator of the manifest, so it files no spec requirement: its proof is `actionlint`, `zizmor` and the post-merge read of the workflow runs after the pin update.
- `src/devops_cli/github/check_verdict.py`: `PRCheckItem` carries `check_suite_id`, read from `check_suite.id` of the check-run reply, so a check run finds its GitHub Actions workflow run.
- `src/devops_cli/roadmap/incident.py`: `evaluate_required_check_triggers` reads the workflow runs of the head commit one time and files no incident for a red required check whose workflow run GitHub has not completed, or whose first attempt completed less than 15 minutes before the evaluation. It files the incident for a completed workflow run in its second or later attempt, for a first attempt that ended 15 minutes ago or more, and for a check with no workflow run data. This is a behavior change of the roadmap `incident` step that a consumer observes, so the change has a spec delta.
- `src/devops_cli/config/constants.py`: `CONST_ROADMAP_INCIDENT_TRANSIENT_RERUN_GRACE_MINUTES = 15`, next to the other `CONST_ROADMAP_INCIDENT_*` constants (`src/devops_cli/config/constants.py:5023-5026`).
- `docs/CLUSTER.md`: one bullet of the section "Incident responder" states the gate of a red required check.
- The change fits one pull request.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `roadmap-incident`: a red required check of `main` whose GitHub Actions workflow run is not completed, or whose first attempt completed less than 15 minutes before the evaluation, files no incident. A red required check whose completed workflow run is in its second or later attempt, and one with no workflow run data, file the incident.

## Impact

- Changed source: `src/devops_cli/github/check_verdict.py`, `src/devops_cli/roadmap/incident.py`, `src/devops_cli/config/constants.py`.
- Tests: `tests/roadmap/test_roadmap_incident.py`, and one `LIMITS` entry for `CONST_ROADMAP_INCIDENT_TRANSIENT_RERUN_GRACE_MINUTES` in `tests/roadmap/test_roadmap_limit_classes.py` because `test_every_numeric_limit_of_the_roadmap_jobs_has_a_class` asserts a class and a reason for every numeric `CONST_ROADMAP_*` value. No test is written for the workflow file: no test can assert a workflow condition without reading the file, and the rule of the repository refuses a test that reads a manifest. The workflow change is proved by `uv run pre-commit run actionlint --hook-stage manual --all-files`, `uv run pre-commit run zizmor --hook-stage manual --all-files` and the post-merge read of the workflow runs named under "Workflow follow-up" of `tasks.md`.
- Documents: `docs/CLUSTER.md`.
- One new request for each run of the incident step with a failed required check: `GET /repos/<owner>/<name>/actions/runs?head_sha=<sha>&per_page=100`. The token of the incident step already holds `actions: read` (`src/devops_cli/config/constants.py:1870-1875`), and the endpoint is the Actions runs read that `src/devops_cli/github/metrics.py:1508` already uses.
- No new dependency, setting, environment variable, manifest or egress host. No change to the incident body, the episode key, the repeat comment or the Alertmanager and SLO triggers.

## Feasibility

**Premise verdict:** holds

- The workflow takes a `pull_request` run only: `.github/workflows/rerun-transient.yml:33-36` sets `if: github.event.workflow_run.event == 'pull_request' && github.event.workflow_run.run_attempt == 1 && github.event.workflow_run.conclusion != 'success'`. Its `workflow_run` trigger (`.github/workflows/rerun-transient.yml:15-28`) lists nine workflows and types `completed` only, so GitHub already starts the workflow for a completed `push` run of `main` and the job `if` is the one condition that leaves it out.
- The workflow already holds `actions: write` (`.github/workflows/rerun-transient.yml:40`), so it can start a new attempt. The incident step holds `actions: read` only (`CONST_GITHUB_APP_INCIDENT_TOKEN_PERMISSIONS`, `src/devops_cli/config/constants.py:1870-1875`), as the issue states.
- The incident step files at once: `evaluate_required_check_triggers` reads the check runs of the head commit (`src/devops_cli/github/check_verdict.py:393`) and appends one `IncidentSignal` for each failed check whose name the rules of `main` require, with no read of the workflow run (`src/devops_cli/roadmap/incident.py:1037-1090`).
- The CronJob `roadmap-incident` runs the step every 10 minutes (`docs/CLUSTER.md:337`), so a 15-minute window spans about two runs before the incident files.
- The reply shapes of the two GitHub REST endpoints that the gate reads are written in `design.md` under "D2: Link a check run to its workflow run", each with the capture command that gives it. The checkout holds no GitHub credential, so this plan does not run the captures; the implement step runs them and matches the fake payloads of the first test to the captured fields.
- One pull request for the gate and for D1; no dependency and no blocked work for them. The effect of D1 on a `push` run of `main` waits for dan-petty/github-workflows#379 and the pin update that follows it.

## Existing Tool Considered

The alternatives check of 2026-12-31 in the issue body records the verdict `none` and names no open tool. The reuse this change makes is the existing internal reusable workflow `rerun-transient.yml` of `dan-petty/github-workflows` (pinned at `v0.31.0`, `.github/workflows/rerun-transient.yml:38`), which already knows the temporary causes and starts the new attempt for a pull request run. Its script at the pinned commit `357f4f5` leaves each run that is not of a pull request, so the support for a `push` run of the default branch goes to dan-petty/github-workflows#379. This change lets the condition accept a `push` run of `main`, and its effect starts when the pin moves to the release with #379. The remaining part is a small gate in `src/devops_cli/roadmap/incident.py` and one field in `src/devops_cli/github/check_verdict.py`.

No open, maintained library covers "file no incident for a red check of `main` whose first attempt ended less than 15 minutes ago", because the gate reads the workflow run of our own check runs. Cost: about 15,000 tokens to build, 2,000 tokens to keep and 5,000 tokens to fix until it matches a general tool, and about 2 hours elapsed. Internal code deleted: none.
