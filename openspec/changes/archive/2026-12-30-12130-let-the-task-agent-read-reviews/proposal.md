# Proposal: let the task agent read reviews and merged items

## Why

The Service posts its two verdicts as pull request reviews. `read_pull_request` shows comments and comments on lines, and no submitted review. `search_issues` finds open items only. So the task agent cannot measure the review results of a week (#12130). For #12077, an agent copied each review into the issue by hand.

## What Changes

- `read_pull_request` gets the part "Reviews", under the trust rule, the masker and the paging of the other parts.
- `search_issues` gets `state`, `since`, `until` and `label`. Code builds the search qualifiers.
- `GitHubClient.search_items` holds the search. `search_open_items` calls it, so its callers do not change.
- Fits one pull request.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `roadmap-task`: the task agent reads submitted reviews, and finds closed and merged items by date and label.

## Impact

- Source: `src/devops_cli/github/client.py`, `src/devops_cli/roadmap/task_github.py`.
- Document: `docs/roadmap/task.md`.
- One more read request for each `read_pull_request`. It counts against `service.github_requests_per_hour`, as each read does.
- No new permission: the run reads pull requests now.

## Feasibility

`GET /repos/{owner}/{repo}/pulls/{number}/reviews` gives the author, the relation of the author, the state, the head and the text of each review. The issue search of GitHub has the qualifiers `is:merged`, and `merged:` and `closed:` with a range of days.

## Existing Tool Considered

The GitHub client and the tools of the task agent, which this change extends. No new tool or library. Cost: about 15,000 tokens and one hour to build.
