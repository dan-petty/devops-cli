# Tasks

## 1. File no incident for a recent first attempt

Kind: behavior. Reads: `src/devops_cli/roadmap/incident.py`, `src/devops_cli/github/check_verdict.py`, `src/devops_cli/config/constants.py`, `tests/roadmap/test_roadmap_incident.py`, `tests/roadmap/test_roadmap_limit_classes.py`. Changes: `tests/roadmap/test_roadmap_incident.py`, `tests/roadmap/test_roadmap_limit_classes.py`, `src/devops_cli/github/check_verdict.py`, `src/devops_cli/roadmap/incident.py`, `src/devops_cli/config/constants.py`.

- [ ] 1.1 Write the failing tests first in `tests/roadmap/test_roadmap_incident.py`. Use the existing `_setup_github_repo_base`, `_failed_run`, `_gh_answer`, `_now` and `evaluate_required_check_triggers`. Run the two captures of design D2 first through the repository wrapper `devops gh api` in place of `gh api`, and give the fake payloads the fields that they show: a check run with `"check_suite": {"id": 455}` and, answered at `GET /repos/{_REPO}/actions/runs?head_sha=abc1234&per_page=100`, a reply `{"workflow_runs": [{"check_suite_id": 455, "run_attempt": ..., "status": ..., "updated_at": ...}]}` whose `updated_at` is relative to `_now()`. Add these tests: a red required check whose workflow run is `run_attempt` 1, `status` `completed` and ended 5 minutes before `now` gives no signal; `run_attempt` 1, `status` `in_progress`, `updated_at` 1 minute before `now` gives no signal; `run_attempt` 2 and `status` `in_progress` gives no signal; `run_attempt` 2 and `completed` gives one signal; `run_attempt` 1 and `completed` with `updated_at` 15 minutes before `now` gives one signal; a check run with no `check_suite` and no workflow run gives one signal; and a refused read of the workflow runs gives one signal with no error. On the base, the first two tests fail because the function files the incident at once.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_incident.py` (fails before 1.2, passes after)
- [ ] 1.2 Implement the gate. Add `check_suite_id: int = 0` to `PRCheckItem` and fill it in `_check_run_dict_to_item` from `check_suite.id` of the check-run reply in `src/devops_cli/github/check_verdict.py`. Add `CONST_ROADMAP_INCIDENT_TRANSIENT_RERUN_GRACE_MINUTES = 15` to `src/devops_cli/config/constants.py` next to the other `CONST_ROADMAP_INCIDENT_*` constants and import it in `src/devops_cli/roadmap/incident.py`. Add one entry for that constant to `LIMITS` in `tests/roadmap/test_roadmap_limit_classes.py`, with class `other` and the reason `the 15-minute window before an incident files for a red required check of main`: `test_every_numeric_limit_of_the_roadmap_jobs_has_a_class` fails until the entry exists. In `evaluate_required_check_triggers`, read `/repos/{repo}/actions/runs?head_sha={head_sha}&per_page={DEFAULT_GH_REST_PER_PAGE}` one time through `session.rest("GET", ...)`, index `workflow_runs` by `check_suite_id`, and suppress the signal of a check whose workflow run is not `completed`, or is a `run_attempt` 1 that is `completed` with an `updated_at` less than the constant in minutes before `now`. File the signal in every other case, including a failed read, a missing run, a missing `updated_at` and a time without a timezone. Put the decision in one helper of the module so the function stays under the complexity and nesting caps of `CONTRIBUTING.md` Quality limits.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_incident.py tests/roadmap/test_roadmap_limit_classes.py`
  - Verification: `$ uv run ruff check src/devops_cli/roadmap/incident.py src/devops_cli/github/check_verdict.py src/devops_cli/config/constants.py tests/roadmap/test_roadmap_incident.py`
  - Verification: `$ uv run mypy src/devops_cli/roadmap/incident.py src/devops_cli/github/check_verdict.py`
  - Verification: `$ uv run ruff check tests/roadmap/test_roadmap_limit_classes.py`
- [ ] 1.3 Prove that the other readers of the check runs and the roadmap jobs still pass.
  - Verification: `$ uv run pytest -n 4 tests/roadmap tests/github tests/invariants`

## 2. Take a failed `push` run of `main` in the rerun workflow

Kind: workflows. Reads: `.github/workflows/rerun-transient.yml`. Changes: `.github/workflows/rerun-transient.yml`.

- [ ] 2.1 Change the job condition of `.github/workflows/rerun-transient.yml` to design D1: a `pull_request` run, or a `push` run whose `head_branch` is `main`, in `run_attempt` 1, with a conclusion other than `success`. Update the comment that heads the file to name a `push` run of `main` too. Keep the `workflow_run` trigger, the workflow list, `gate-jobs` and the permission list. The shared script at the current pin leaves a run that is not of a pull request, so D1 starts nothing for a `push` run of `main` until task 2.2 moves the pin.
  - Verification: `$ uv run pre-commit run actionlint --hook-stage manual --all-files`
  - Verification: `$ uv run pre-commit run zizmor --hook-stage manual --all-files`
- [ ] 2.2 Move the pin of the reusable workflow in `.github/workflows/rerun-transient.yml` from the commit of `v0.31.0` to the commit of the release tag of dan-petty/github-workflows that holds dan-petty/github-workflows#379. Update the tag comment beside the pin. This task depends on dan-petty/github-workflows#379: do not tick it before that release exists. The `Rerun transient` job then starts the failed jobs of a `push` run of `main` again, and acceptance criterion 1 holds.
  - Verification: `$ uv run pre-commit run actionlint --hook-stage manual --all-files`
  - Verification: `$ uv run pre-commit run zizmor --hook-stage manual --all-files`

## 3. Document the gate of a red required check

Kind: documents. Reads: `docs/CLUSTER.md`, `src/devops_cli/roadmap/incident.py`. Changes: `docs/CLUSTER.md`.

- [ ] 3.1 Add one bullet under "Incident responder" of `docs/CLUSTER.md`, after "One comment for each episode", that states the gate of design D4: the step files no incident for a red required check of `main` whose workflow run GitHub has not completed, or whose first attempt completed less than 15 minutes before the run, and it files the incident for a completed workflow run in its second or later attempt. The bullet also says that the workflow `rerun-transient.yml` starts the failed jobs of a `pull_request` run or a `push` run of `main` one time. Write it in ASD-STE100.
  - Verification: `$ uv run devops docs check`
  - Verification: `$ uv run pre-commit run rumdl-check --all-files`

## Workflow follow-up

- Archive the change with `uv run devops openspec archive 12317-file-no-incident-for-a-temporary` after every task is ticked and the checks pass.
- Pending an agent: after task 2.2 moves the pin and this change merges, read the workflow runs of the rerun workflow with `uv run devops gh api "repos/dan-petty/devops-cli/actions/workflows/rerun-transient.yml/runs?per_page=10" --jq '.workflow_runs[] | {event, conclusion, created_at}'` and the check runs of the newest `main` commit with `uv run devops gh api "repos/dan-petty/devops-cli/actions/runs?branch=main&event=push&per_page=5" --jq '.workflow_runs[] | {name, run_attempt, conclusion}'`, and post both in one comment on #12317. A `Rerun transient` run with conclusion `success` beside a failed `push` run of `main`, and a rerun run with `run_attempt` 2, show that the workflow accepted the push event. Run this read only after task 2.2: the script at the current pin starts nothing for a `push` run of `main`.
- Pending an agent: read the check runs of the head commit of `main` with `uv run devops gh api "repos/dan-petty/devops-cli/commits/main/check-runs?per_page=100" --jq '.check_runs[] | {name, check_suite_id: .check_suite.id, conclusion}'` and the workflow runs with `uv run devops gh api "repos/dan-petty/devops-cli/actions/runs?per_page=20" --jq '.workflow_runs[] | {id, check_suite_id, run_attempt, status, event, head_branch, updated_at}'`, and post in that comment whether a workflow run of a check run carries the `check_suite_id` of the check run. That read confirms the link of design D2 on a real reply.
- Pending a person: review the diff in tuicr (`tuicr -r origin/main..HEAD`).
