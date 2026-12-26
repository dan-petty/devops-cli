# Proposal

## Why

The body of an incident of the trigger `red_required_check` holds only the name of the check and the word `failure` (#11588). When the required check is a gate that joins other jobs, the body names no failed child job, no failed step and no error line. The refine job then plans from a cause that it guessed.

## What Changes

- The body of a new incident of a red required check lists each failed check of the head commit with its failed steps, and then the last 10 error lines of the log of each failed job, for the first 5 jobs. The checks that no rule requires come first, because a gate names no cause.
- Each line goes through `sanitize_public_text`, has at most 500 characters and stands in a fenced code block.
- When GitHub gives no job or no log, or when the log names no error, the incident stays and the entry of the job gives the reason.
- The incident job reads the jobs and the logs only for a new issue. A run that finds the incident open sends no such request.
- `fetch_job_log` of `src/devops_cli/github/run_view.py` reads the log of one job with `gh api`, also while its run is still in progress.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `roadmap-incident`: added requirements state which failed checks, steps and log lines the body of a new incident holds, their limits, what the body says when a log is missing, and that an open incident costs no such read.
- `roadmap-refine/proposal`: an added requirement states that the refine proposal request holds the failed job name, failed step and error lines of the incident body.

## Impact

- Source: `src/devops_cli/roadmap/incident.py`, `src/devops_cli/github/run_view.py`, `src/devops_cli/config/constants.py`.
- Tests: `tests/roadmap/test_roadmap_incident.py`, `tests/roadmap/test_roadmap_limit_classes.py`.
- No new dependency, command, option, setting, manifest, metric or egress. The sweep evaluates this trigger with the token of the App, which holds `actions: read`.

Sample source: https://docs.github.com/en/rest/actions/workflow-jobs#get-a-job-for-a-workflow-run and https://docs.github.com/en/rest/actions/workflow-jobs#download-job-logs-for-a-workflow-run

## Feasibility

**Premise verdict:** holds

- `evaluate_required_check_triggers` set `details` to the name and the state of the required check only. `read_check_runs` already gives each failed check of the commit with its link.
- `failed_log` already reads the log of a failed check for the fix-checks step, but its command refuses the log while the run is in progress.
- The log names no step, so the name of the failed step comes from the REST answer of the job.
- The refine proposal request holds the body of the issue, so the lines of the incident body reach refine.

## Existing Tool Considered

The alternatives check of 2026-12-25 records the verdict `none`. `gh api` downloads the log of a job, so the change builds no download path. Build cost: about 140 lines of code, about 180 lines of tests and 60,000 tokens. Internal code deleted: none.
