# Proposal: #10768

## Why
The task agent cannot read a linked issue, a pull request or a comment thread. A `task(investigate)` or `task(audit)` item that names another issue cannot be answered.

## What Changes
Add 3 read-only GitHub tools to the task agent: `read_issue`, `read_pull_request` and `search_issues`. Add the setting `roadmap.task.read_max_chars`.

## Capabilities
Modifies `roadmap-task`.

## Impact
The agent reads the repository of the item and `service.repos` only. Each read counts against `service.github_requests_per_hour`. The token permissions do not change.

## Feasibility
`GitHubClient` already has `get_issue`, `get_issue_comments`, `get_pull_status`, `get_pull_files` and `search_open_items`. `read_check_runs` reads checks with the session. The session paces and charges each request.

## Existing Tool Considered
The existing GitHub client and its readers. No new HTTP code and no `gh` call.
