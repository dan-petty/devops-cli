# Proposal: #12219

## Why
A short outage of GitHub fails a whole run of `roadmap-sweep`. A read is sent again at most 2 times within about 5 seconds, and then the sweep ends with status 1. Argo retries only status 75, so the Workflow fails, `ArgoWorkflowFailed` fires and the incident step opens an issue. The next sweep 5 minutes later has no fault. The error also gets the class `ci_infra`, so an outage counts toward the pause of the row.

## What Changes
- `src/devops_cli/roadmap/sweep.py`: `keep_going` keeps with each failed part whether each of its errors is transient (`FailedPart`).
- `src/devops_cli/commands/roadmap_jobs.py`: a sweep whose failures are all transient ends with status 75. `devops roadmap metrics` keeps status 1.
- `src/devops_cli/exceptions/git.py`: `GitHubUnreadError` has `is_outage`. The session, the `gh` read of the store and the read of the rate limit set it for a 5xx answer and for no answer.
- `src/devops_cli/roadmap/failure.py`: `failure_class_of` gives `network` for such an error.
- `INFRA_CLASSES` and the non-size causes of `split` hold `network`, so an outage keeps the treatment that it had as `ci_infra`.

The change fits one pull request.

## Capabilities

### Modified Capabilities
- `roadmap-sweep`: a sweep that only a transient fault failed ends with status 75.
- `roadmap-failure-taxonomy`: an outage of GitHub is a network failure.
- `roadmap-alternatives/selection`: the wait after an outage is 5 minutes.

## Impact
A short outage ends in a retry and no alert. After the third retry fails too, the Workflow fails and the alert fires as before. An item that an outage failed waits 5 minutes and not 1 hour. The result lines of such a failure have `class=network` and `infra=true`.

## Feasibility
**Premise verdict:** holds.

- The WorkflowTemplate `roadmap-sweep` already has 3 retries of status 75, after 30 seconds, 1 minute and 2 minutes. They fit in its `activeDeadlineSeconds` of 600.
- `is_transient_fault` in `src/devops_cli/roadmap/failure.py` already names the transient errors.
- `run_due_jobs` raises the error of a row in the group of a `RoadmapRunError`, so the check reads the members of the group.
- Not each `GitHubUnreadError` is an outage: a listing past its page cap raises it too, and a new try does not change that. The class `network` suspends no row, so only `is_outage` gives it.

## Existing Tool Considered
Argo Workflows `retryStrategy` does the wait and the retry, as for `rag-ingest` (#9373). The change adds no retry loop to devops-cli.
