# Design

## Context

See `proposal.md` - Why.

`evaluate_required_check_triggers` (`src/devops_cli/roadmap/incident.py:1037`) reads the head commit of `main`, the required check names of the rules of `main`, and then the check runs of that commit through one `read_check_runs` call (`src/devops_cli/github/check_verdict.py:393`). `_check_run_dict_to_item` turns each REST check run into a `PRCheckItem` (`:205`), and the function appends one `IncidentSignal` for each item with `CheckBucket.FAIL` whose name is required. `_ACTIONS_JOB_RE` finds the Actions job id of a failed check in its `html_url` (`src/devops_cli/roadmap/incident.py:950`).

`.github/workflows/rerun-transient.yml` runs on `workflow_run` of nine workflows with type `completed` (`:15-28`). Its job condition takes a `pull_request` run in its first attempt only (`:33-36`), and then calls the reusable workflow `dan-petty/github-workflows/.github/workflows/rerun-transient.yml@357f4f52d47d7670773bfbe886056331dd4d3557` with `actions: write` (`:38-46`). At that pin, `scripts/rerun-transient.sh` leaves each run that is not of a pull request:

```bash
[ "$(field .event)" = pull_request ] || leave "it is no run of a pull request."
[ "$(field .head_repository.full_name)" = "$repository" ] || leave "the pull request comes from a fork."
pull=$(field '.pull_requests[0].number // empty')
[ -n "$pull" ] || leave "the pull request is closed."
```

At `v0.31.0`, the shared script starts no failed job of a `push` run of `main`. Release `v0.32.0` (commit `a7085990d401a22fd6f9baf534144a973404b691`) holds dan-petty/github-workflows#379, which adds a `push` run of the default branch when the run is of the newest commit of that branch. The script writes no comment for a push, because there is no pull request. It also waits 5 minutes after a fault of a container registry before the new attempt (dan-petty/github-workflows#376); the 15 minutes of the incident gate cover this wait. CronJob `roadmap-incident` runs the incident step every 10 minutes (`docs/CLUSTER.md:337`).

## Goals / Non-Goals

**Goals:**

- The rerun workflow accepts a first-attempt `push` run of `main` whose log shows a temporary cause, and starts its failed jobs again with the pin at `v0.32.0`.
- `evaluate_required_check_triggers` files no incident for a red required check whose workflow run GitHub has not completed, or whose first attempt completed less than 15 minutes before the evaluation.
- Every other red required check files the incident as today, also when the workflow run cannot be read or found.

**Non-Goals:**

- Read job logs in the incident step to judge whether the cause is temporary. The reusable workflow does that.
- Start a workflow attempt from the incident step.
- Change the incident body, the evidence reads, the episode key, the repeat comment or any Alertmanager or SLO trigger.
- Change the workflow list or the `gate-jobs` input.

## Decisions

### D1: Accept a `push` run of `main` in the rerun workflow

Change the job condition of `.github/workflows/rerun-transient.yml:33-36` to:

```yaml
    if: >-
      (github.event.workflow_run.event == 'pull_request' ||
        (github.event.workflow_run.event == 'push' &&
         github.event.workflow_run.head_branch == 'main')) &&
      github.event.workflow_run.run_attempt == 1 &&
      github.event.workflow_run.conclusion != 'success'
```

`run_attempt == 1` and `conclusion != 'success'` stay, so GitHub starts one new attempt for each failed run, not another attempt for a run that already got one. The `workflow_run` trigger already fires for a `push` run of `main`: it lists workflows and the type `completed` and no branch filter (`.github/workflows/rerun-transient.yml:15-28`). `head_branch` of a `push` workflow run is the branch that received the push.

The condition of D1 and the pin move to `v0.32.0` are one edit of `.github/workflows/rerun-transient.yml`. Release `v0.32.0` (commit `a7085990d401a22fd6f9baf534144a973404b691`) holds dan-petty/github-workflows#379, so the script at the new pin starts the failed jobs of a `push` run of `main` again when the run is of the newest commit of that branch. The two actions go in one commit. Acceptance criterion 1 then holds after the merge. The post-merge read of the rerun workflow is a pending agent check of `tasks.md`.

Update the comment that heads the file (`:3-10`), which names pull requests only, to say that the job covers a pull request run and a `push` run of `main`. The permission list (`:39-43`) stays as it is; the reusable workflow decides what it writes.

### D2: Link a check run to its workflow run through `check_suite.id`

Add `check_suite_id: int = 0` to `PRCheckItem` (`src/devops_cli/github/check_verdict.py:71`) and fill it in `_check_run_dict_to_item` from `cr.get("check_suite", {}).get("id")`, with `0` when the reply names no check suite. `PRCheckItem` is a pydantic model whose default keeps every other constructor call unchanged (`src/devops_cli/github/check_verdict.py:141`, `:185`).

In `evaluate_required_check_triggers`, after `read_check_runs`, read the workflow runs of the head commit one time:

- endpoint: `/repos/{repo}/actions/runs?head_sha={head_sha}&per_page={DEFAULT_GH_REST_PER_PAGE}` through `session.rest("GET", ...)`, the read that `src/devops_cli/roadmap/incident.py:1053` already uses for the branch;
- index the list `workflow_runs` of the reply by `check_suite_id`;
- a `GitHubOperationError`, a reply that is not a mapping, or a `workflow_runs` that is not a list leaves an empty index, and each red required check then files the incident as it does today;
- a check whose `check_suite_id` is `0` or holds no entry of the index files the incident as it does today.

The two reply shapes that the gate reads, from the check-run API and the workflow-run API:

Sample source: https://docs.github.com/en/rest/checks/runs#list-check-runs-for-a-git-ref and the capture `devops gh api "repos/dan-petty/devops-cli/commits/main/check-runs?per_page=100" --jq '.check_runs[] | {name, status, conclusion, check_suite_id: .check_suite.id}'`

Sample source: https://docs.github.com/en/rest/actions/workflow-runs#list-workflow-runs-for-a-repository and the capture `devops gh api "repos/dan-petty/devops-cli/actions/runs?head_sha=<head sha of main>&per_page=100" --jq '.workflow_runs[] | {id, check_suite_id, run_attempt, status, event, head_branch, updated_at}'`

The first test of task 1.1 uses these fields: a check run with `check_suite` of `{"id": 455}` and a workflow run with `check_suite_id` 455.

### D3: The grace rule

Add `CONST_ROADMAP_INCIDENT_TRANSIENT_RERUN_GRACE_MINUTES: Final[int] = 15` to the block of the other incident constants (`src/devops_cli/config/constants.py:5023-5026`) and import it in `src/devops_cli/roadmap/incident.py` (`:20-25`).

Add one helper in `src/devops_cli/roadmap/incident.py` that takes the check item, the indexed workflow run (or none) and `now`, and answers whether the incident is suppressed. It answers that the incident is suppressed in exactly two cases:

- a workflow run exists and its `status` is not `completed`, whatever its `run_attempt`;
- a workflow run exists, its `status` is `completed`, its `run_attempt` is `1`, its `updated_at` parses as a time with a timezone, and `now - updated_at` is less than `CONST_ROADMAP_INCIDENT_TRANSIENT_RERUN_GRACE_MINUTES` minutes.

It answers in every other case that the incident files: a completed run with `run_attempt` 2 or more, a first attempt that ended 15 minutes ago or more, no workflow run, no `updated_at` and no parseable time. So the gate suppresses only on evidence of an unfinished run or of a recent first attempt, and a read that gives nothing keeps the incident of today. The unfinished case covers any attempt on purpose: a rerun of a job leaves the failed check run of the previous attempt as the latest run of that check until the new job ends (`latest_run_of_each_check`, `src/devops_cli/github/check_verdict.py:271`), so the step files no incident while the new attempt runs. The comparison uses `now` of the job (`run_incident_job`, `src/devops_cli/roadmap/incident.py:1550`), so the tests fix it through the `now` argument of `evaluate_required_check_triggers`.

The failed checks of the head commit stay the input of the evidence section: a suppressed check changes no body, because the check files no issue.

### D4: One bullet of the incident documentation

Add one bullet under "Incident responder" in `docs/CLUSTER.md`, after "One comment for each episode" (`docs/CLUSTER.md:351`), that states the gate: the step files no incident for a red required check of `main` whose workflow run GitHub has not completed, or whose first attempt completed less than 15 minutes before the run, and it files the incident for a completed workflow run in its second or later attempt. It names the rerun workflow as the start of the second attempt and `CONST_ROADMAP_INCIDENT_TRANSIENT_RERUN_GRACE_MINUTES`. Write it in ASD-STE100.

## Rejected alternatives

- **Read the workflow run from the `html_url` of the check run.** `_ACTIONS_JOB_RE` already reads the job id out of the link (`src/devops_cli/roadmap/incident.py:950`), and the link of a failed job holds the run id too (`https://github.com/<owner>/<name>/actions/runs/70/job/<id>`, the form the existing test fixture `_failed_run` of `tests/roadmap/test_roadmap_incident.py:410` holds). Rejected because the gate would then rest on the text of a URL that no API schema documents, and it would make one request for each run, while the commit listing makes one request and reads the documented `check_suite_id` field.
- **Read the check runs a second time inside `evaluate_required_check_triggers`.** `read_check_runs` already reads every page of the check runs of the head commit (`src/devops_cli/github/check_verdict.py:393`) and `_check_run_dict_to_item` already holds the reply dict (`:205`). A second read adds a request and a second fail-closed path with no new data.
- **Match a workflow run by workflow name and head SHA.** The check-run reply names the reporting app and not the workflow (`_check_run_dict_to_item` sets `workflow` from `app.name`, `src/devops_cli/github/check_verdict.py:205-212`), and two workflows of one repository can hold one display name, so the match would be ambiguous.
- **Start the new attempt from the incident step.** The incident token holds `actions: read` and no Actions write (`CONST_GITHUB_APP_INCIDENT_TOKEN_PERMISSIONS`, `src/devops_cli/config/constants.py:1870-1875`), so GitHub answers the request with a refusal.
- **Suppress a red required check for a fixed 15 minutes without the workflow-run read.** A true failure of a second attempt would then also wait 15 minutes before its incident, and a check that the rerun workflow never touches would wait the same way. The acceptance criteria of #12317 ask for the attempt number, so the gate reads it.
- **Suppress the incident when the workflow-run read fails.** Then a read that GitHub refuses (a revoked permission, HTTP 403, an outage) hides every red required check of `main` for as long as it lasts. The gate fails toward filing.

## Risks / Trade-offs

- A fault that the reusable workflow does not recognize as temporary leaves `main` red for the 15-minute window before the incident files. Mitigation: the window is one constant, and the incident still files at its end; no fault stays invisible.
- A first attempt of a run that is cancelled or times out: the incident step files only for `CheckBucket.FAIL`, and a cancelled check lands in `CheckBucket.CANCEL` (`BUCKET_CLASSIFIER_MAP`, `src/devops_cli/github/check_verdict.py:47-68`), so a cancel files no incident.
- Each run of the incident step with a failed required check makes one more GitHub request (`/actions/runs?head_sha=`). Mitigation: one request for the commit, whatever the count of failed checks, and no request when no required check failed.
- The condition of D1 and the pin move to `v0.32.0` go in one commit, so the job never runs the `v0.31.0` script for a `push` run of `main`. Mitigation: task 2.1 of this change holds both actions in one edit, and a test of the workflow condition does not exist by the rule of the repository. The incident gate still files at the end of the window.
- A `push` run of `main` has no pull request to comment on. The script at `v0.32.0` writes no comment for a push.

## Open Questions

- The name of the query parameter that filters the Actions runs by commit, and the field name of the check suite of a workflow run, come from the documented schemas of the two endpoints and from the two capture commands of D2. The captures read the newest commit of `main` of `dan-petty/devops-cli`. This checkout holds no GitHub credential, so the captures are a task of the implement step.

## Migration Plan

No migration. The gate reads a new optional field of `PRCheckItem` and a new endpoint the token can already read. A revert of the workflow condition restores the `pull_request` rule, and a red first attempt of `main` then files the incident again after the 15-minute window. D1 takes effect on a `push` run of `main` with the pin move to `v0.32.0` in the same commit as the condition.
