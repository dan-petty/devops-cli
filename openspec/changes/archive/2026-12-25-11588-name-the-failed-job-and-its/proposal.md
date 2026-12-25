# Proposal

## Why

The body of an incident of the trigger `red_required_check` holds only the name of the check and the word `failure` (#11588). When the required check is a gate that joins other jobs, the body names no failed child job, no failed step and no error line. The refine job then plans from a cause that it guessed.

## What Changes

- `evaluate_required_check_triggers` of `src/devops_cli/roadmap/incident.py` reads the check runs of the head commit of `main` and lists each failed check run in the incident `details`, with its failed step and at most 10 sanitized error lines of its job log in a fenced code block.
- A log that GitHub does not give leaves the incident signal in place and adds one line that says that the log is not available.
- `GitHubSession` gains a download read for a GitHub API path that answers with a redirect to a log file. The API request uses the session token on `api.github.com`; the redirect target is fetched at the public egress level with no credential.
- `CONST_ROADMAP_INCIDENT_FAILED_LOG_LINES` holds the limit of 10 error lines for each failed job.
- The incident body, and therefore the refine proposal request that reads the issue body, holds the failed job names, failed steps and error lines.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `roadmap-incident`: added requirements state that a failed required check lists each failed check run of the commit with its failed step, caps and sanitizes each failed job log in a fenced code block, keeps the signal when the log is missing, and files these lines in the incident body.
- `roadmap-refine/proposal`: an added requirement states that the refine proposal request holds the failed job name, failed step and error lines of the incident body.

## Impact

- Source: `src/devops_cli/roadmap/incident.py`, `src/devops_cli/github/session.py`, `src/devops_cli/github/session_transport.py`, `src/devops_cli/config/constants.py`.
- Tests: `tests/roadmap/test_roadmap_incident.py`, `tests/github/test_github_session.py`, `tests/roadmap/test_roadmap_limit_classes.py`.
- No new dependency, command, option, setting, manifest, metric or egress. The incident `details` text changes, so the incident issue body changes.
- The change fits one pull request.

Sample source: https://docs.github.com/en/rest/checks/runs#list-check-runs-for-a-commit, https://docs.github.com/en/rest/actions/workflow-jobs#get-a-job-for-a-workflow-run and https://docs.github.com/en/rest/actions/workflow-jobs#download-job-logs-for-a-workflow-run

## Feasibility

**Premise verdict:** holds

- On this tree, `evaluate_required_check_triggers` (`src/devops_cli/roadmap/incident.py:899-946`) sets `details` to `Check \`<name>\` concluded \`<state>\`` at line 940. `read_check_runs` gives each `PRCheckItem` only `name`, `state`, `bucket`, `workflow` and `link` (`src/devops_cli/github/check_verdict.py:76-84`).
- `git grep -n "actions/jobs" -- src` prints no line: no roadmap code reads an Actions job or a job log. `git grep -n "read_check_runs(" -- src` prints 11 call sites, so the shared check-run read stays unchanged.
- The GitHub REST API documentation gives the job schema at `https://docs.github.com/en/rest/actions/workflow-jobs#get-a-job-for-a-workflow-run` (`steps[]` holds `name`, `status` and `conclusion`) and the log endpoint at `https://docs.github.com/en/rest/actions/workflow-jobs#download-job-logs-for-a-workflow-run` (HTTP 302 with a `Location` header). The check-run fixture `tests/fixtures/github/check_runs_pr_5357_head.json:12` shows a GitHub Actions check run whose `id` `131738655582` equals the job id in its `html_url` `https://github.com/dan-petty/devops-cli/actions/runs/43380455554/job/131738655582`.
- `session_transport.refuse_other_origins` (`src/devops_cli/github/session_transport.py:183-199`) refuses a redirect off `api.github.com`, so the job-log 302 cannot go through `session.rest`. The change adds a narrow download read to `GitHubSession`.
- The refine proposal request sets `"body": current_body` (`src/devops_cli/roadmap/refine/refine.py:5363-5386`) from `store.read_issue_body(item.number)` (`src/devops_cli/roadmap/refine/refine.py:6090`), so the lines of the incident body reach refine.
- `uv run pytest -q -n 4 tests/roadmap/test_roadmap_incident.py -k "red_required_check_on_main"` passed 1 test on this tree.

## Existing Tool Considered

The alternatives check of 2026-12-25 records verdict `none`: no open, maintained tool or library reads the failed child jobs, steps and logs of a GitHub check run. The GitHub REST API is the interface, and the repository already holds the GitHub session, error classification and pacing. Build cost: about 220 lines of code and tests, about 40,000 tokens to build, keep and fix, and about 1 day of work. Internal code deleted: none.
