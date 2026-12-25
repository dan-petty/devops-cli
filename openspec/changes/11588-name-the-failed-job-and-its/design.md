# Design

## Context

See `proposal.md` for the problem. The facts that shape the design, each verified in this checkout:

- `evaluate_required_check_triggers` (`src/devops_cli/roadmap/incident.py:899-946`) reads `read_check_runs` at line 920 and writes only `Check \`<name>\` concluded \`<state>\`` at line 940.
- `read_check_runs` (`src/devops_cli/github/check_verdict.py:393-420`) returns `PRCheckItem` objects with `name`, `state`, `bucket`, `workflow` and `link` (`src/devops_cli/github/check_verdict.py:76-84`), so the raw check-run id and the check-run app are not available there.
- `SessionGitHubAPI` follows redirects on the session's client, and `refuse_other_origins` (`src/devops_cli/github/session_transport.py:183-199`) refuses any hop off `api.github.com`. The GitHub job-log endpoint answers HTTP 302 to a download URL on another host.
- The recorded fixture `tests/fixtures/github/check_runs_pr_5357_head.json:12` holds a GitHub Actions check run with `id` `131738655582` and `html_url` `https://github.com/dan-petty/devops-cli/actions/runs/43380455554/job/131738655582`: the check-run id is the job id for this Actions run.
- The refine proposal request reads the issue body at `src/devops_cli/roadmap/refine/refine.py:6090` and sends it as `"body": current_body` at `src/devops_cli/roadmap/refine/refine.py:5386`.

Sample source: https://docs.github.com/en/rest/checks/runs#list-check-runs-for-a-commit, https://docs.github.com/en/rest/actions/workflow-jobs#get-a-job-for-a-workflow-run and https://docs.github.com/en/rest/actions/workflow-jobs#download-job-logs-for-a-workflow-run

## Goals / Non-Goals

**Goals:**

- The signal of a failed required check names each failed check run of the same head commit, its failed step and at most 10 sanitized error lines of its job log in a fenced code block.
- A missing or unreadable job log or job detail adds a line and keeps the incident signal.
- The filed incident body, and the refine proposal request that reads it, holds the failed job lines.
- The GitHub session token stays on `api.github.com`; the log download host receives no credential.

**Non-Goals:**

- No change to `read_check_runs` or its 11 call sites (`git grep -n "read_check_runs(" -- src`). Only the incident job reads job logs.
- No change to required-check selection, the episode of a red check, deduplication, labels, assignees or the timeline.
- No full job log, no collapsed log section and no new setting or command.
- No change to refine's request shape or its selection rules. The request already carries the issue body.

## Decisions

### D1: Read failed check runs, steps and logs in `incident.py`

Add private helpers in `src/devops_cli/roadmap/incident.py` next to `evaluate_required_check_triggers`. Read the raw check runs of the head commit once when at least one required check is in `CheckBucket.FAIL`. Keep the latest run of each check with `latest_run_of_each_check` (`src/devops_cli/github/check_verdict.py:281`) and keep the runs whose `classify_check_item` bucket is `CheckBucket.FAIL`. For each failed run, read its job and log, then build `details` after the existing `Check \`<name>\` concluded \`<state>\`` line.

The read happens only for the incident trigger. `read_check_runs` stays unchanged because `src/devops_cli/github/branch_update.py:112`, `src/devops_cli/roadmap/steps/watch.py:566` and the other nine call sites run it on watch rounds and ready checks, where job logs are not needed. The relevant evidence is the call-site count from `git grep -n "read_check_runs(" -- src` and the existing one-request test `tests/github/test_pr_check_verdict.py:611-621`.

### D2: Use the check-run id as the job id for GitHub Actions runs

A GitHub Actions failed check run has `app.slug == "github-actions"` and its `id` is the job id, as `tests/fixtures/github/check_runs_pr_5357_head.json:12` shows. Read `GET /repos/{repo}/actions/jobs/{id}` (`https://docs.github.com/en/rest/actions/workflow-jobs#get-a-job-for-a-workflow-run`) and take the steps whose `classify_check_item(name=step["name"], conclusion=step["conclusion"], status=step["status"]).bucket` is `CheckBucket.FAIL`. Name each failed step with `sanitize_public_text`. A failed check run from another app is listed by name and conclusion with the line `no failed step reported`, and no job request is sent for it. A job read that raises `DevOpsCLIError` writes `job details are not available for \`<name>\`` and does not stop the signal.

### D3: Download a job log through a new `GitHubSession.download` method

`session.rest` cannot read the job-log endpoint because the endpoint answers 302 to a download host and `refuse_other_origins` (`src/devops_cli/github/session_transport.py:183-199`) refuses that hop. Add a narrow download path to the session:

- In `src/devops_cli/github/session_transport.py`, add a `ContextVar` `_NO_REDIRECT` that `SessionGitHubAPI._request` reads when it calls `self._client.request(..., follow_redirects=not _NO_REDIRECT.get())`. Other requests keep `follow_redirects=True`. Add `SessionGitHubAPI.redirect_location(path)` that sets the context value, calls `_make_request` with a GET, catches `RedirectionException` and returns its `Location` header; a missing location or another `HTTPException` goes through `classify_http_error` as a `GitHubOperationError`. Expose it through `RestTransport.redirect_location`.
- In `src/devops_cli/github/session.py`, add `GitHubSession.download(path, *, timeout=DEFAULT_GH_RUN_LOG_TIMEOUT_SECONDS) -> str`. It sends the API GET with the session token through the transport, then fetches the `Location` with `http_client(EgressLevel.PUBLIC, timeout=timeout, follow_redirects=True)` and `request_headers()` only, with no `Authorization` header. A failed status or `httpx2.HTTPError` raises `GitHubOperationError`.

The token goes only to `api.github.com`, and the public fetch is vetted at `EgressLevel.PUBLIC` like every other public HTTP read. The API request keeps the session pacing, quota and retry rules.

### D4: Cap, sanitize and fence the log lines in `details`

Add `CONST_ROADMAP_INCIDENT_FAILED_LOG_LINES: Final[int] = 10` in `src/devops_cli/config/constants.py` beside the incident constants, and add its class `kept` to `LIMITS` in `tests/roadmap/test_roadmap_limit_classes.py`.

Select error lines with one module-level regular expression in `incident.py` that matches `error`, `errors`, `fail`, `failed`, `failure`, `fatal`, `exception`, `traceback` or `panic` as a whole word, in any case. Take at most `CONST_ROADMAP_INCIDENT_FAILED_LOG_LINES` lines. Pass each selected line through `sanitize_public_text` before it enters the text. Put the lines of each job in one block fenced by `code_fence` (`src/devops_cli/roadmap/fence.py:11-16`), so no backtick run in a log line closes the block.

The `details` layout is:

```text
Check `<name>` concluded `<state>`

Failed check runs on `<short sha>`:

- `<job>`: failed step `<step>`.
- `<other job>`: failed step `<step>`; log is not available.

Log lines for `<job>`:

```
<sanitized error line>
```
```

A job with several failed steps names each failed step in the same bullet. A log that raises `DevOpsCLIError` or is empty writes `log is not available for \`<name>\`` in its bullet. A log with no matching error line writes `no error line in the log of \`<name>\``. The `details` text is a message under `src/devops_cli/roadmap/incident.py`, so no command documentation changes.

### D5: Prove the refine proposal request from the filed incident body

No refine code changes: `_proposal_request` (`src/devops_cli/roadmap/refine/refine.py:5363-5386`) sets `"body": current_body`, and `refine_one_item` reads the issue body at `src/devops_cli/roadmap/refine/refine.py:6090`. A test files the incident on the GitHub API fake, takes the created body, and builds `_proposal_request` with that body, then asserts the request body holds the failed job name, failed step and error lines. Add the behavior contract to `roadmap-refine/proposal`.

## Rejected alternatives

- **Extend `read_check_runs` with the job and log reads.** It has 11 call sites (`git grep -n "read_check_runs(" -- src`), including `src/devops_cli/roadmap/steps/watch.py:566` and `src/devops_cli/roadmap/watch_row.py:1640`; a log read there adds GitHub requests to watch and ready paths that need none. The incident trigger is the only caller that needs job logs.
- **Call `session.rest` on the job-log endpoint.** The GitHub documentation gives HTTP 302 and a `Location` header for `GET /repos/{owner}/{repo}/actions/jobs/{job_id}/logs`; `refuse_other_origins` (`src/devops_cli/github/session_transport.py:183-199`) refuses a redirect off `api.github.com`, so `session.rest` raises `GitHubUnreadError` instead of the log text.
- **Run `devops gh run view <run> --log-failed` as a subprocess.** It needs a workflow run id from `html_url`, gives no per-job structure, and the `github_api` fixture refuses a gh child process (`tests/support/fakes/github.py:529-541`); the incident test on the GitHub API fake could not use it.
- **Use `GET /repos/{owner}/{repo}/actions/runs/{run_id}/jobs` and read all jobs of the run.** The run id is not in a `PRCheckItem`, and the list can hold jobs of other commits and other checks. The check run of the same commit already names the failed job.
- **Write the full log in a collapsed section.** The issue body would grow without a bound, and a collapsed section can hold many private values that the summary view hides. The acceptance criteria ask for at most 10 sanitized error lines.
- **Add a refine-specific input field.** The refine request already sends the issue body as `"body"` (`src/devops_cli/roadmap/refine/refine.py:5386`); a second field would duplicate the body and drift from it.

## Risks / Trade-offs

- **One job request and one log request per failed check run.** A commit with many failed jobs sends more GitHub requests. The trigger already reads the check runs once; the job and log reads are bounded to failed runs of the head commit. A missing log degrades to a line and keeps the incident.
- **The check-run id is a job id only for GitHub Actions.** The code sends job requests only when `app.slug == "github-actions"`; another app's failed check run is listed without a failed step.
- **The log host can be unavailable.** The public fetch has no credential and is covered by the public egress policy. A failure raises `GitHubOperationError`, which the incident turns into `log is not available for \`<name>\``.
- **Untrusted log text.** Each error line goes through `sanitize_public_text` before it enters the fenced block, and `_render_incident_body` applies the sanitizer again. `code_fence` picks a fence longer than any backtick run in the text, so a log line cannot close the block.
- **A job with no error line.** The body names the job and failed step and writes that the log holds no error line; it does not guess a cause.

## Open Questions

None.
