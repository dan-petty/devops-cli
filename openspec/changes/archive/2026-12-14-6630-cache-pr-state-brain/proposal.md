## Why

The project brain cached only GitHub issues (`valkey:roadmap:v1:issue:<repo>:<number>`). Signed `pull_request` webhook deliveries wrote nothing to the brain, so `GitHubRoadmapStore.pull_title` always sent a GitHub API request even right after a webhook delivery carried the state.

## What Changes

- Add `BrainStore.PULL_REQUEST` (`pull_request`) to `src/devops_cli/config/constants.py`.
- Extend `WebhookPullRequest` in `src/devops_cli/models/webhooks.py` with `title`, `draft`, `labels`, and `updated_at`.
- Add `PullRequestRecord`, `CachedPullRequest`, `pull_request_key`, `cached_pull_request`, `remember_pull_request`, `forget_pull_request`, and `pull_request_from_event` to `src/devops_cli/roadmap/stores/brain_issues.py` under `valkey:roadmap:v1:pull_request:<owner>/<name>:<number>`, and extend `_remove_private` to remove pull request keys when a repository turns private.
- Update `src/devops_cli/server/routes/webhooks.py` to cache signed `pull_request` deliveries (with newest-wins `updated_at` guard) before waking lanes, and skip private or unknown repositories.
- Update `GitHubRoadmapStore.pull_title` in `src/devops_cli/roadmap/stores/github_store.py` to read fresh cached pull request entries with zero GitHub requests, refresh on miss/stale/offline, and count hits and misses on `devops_cli_brain_cache_total`.

## Capabilities

### Modified Capabilities

- `project-brain/shared-cache`: Cache pull request state under `valkey:roadmap:v1:pull_request:<owner>/<name>:<number>` from signed webhooks and `GitHubRoadmapStore.pull_title` with newest-wins updates, private-repo exclusion/removal, and cache hit/miss metrics.

## Impact

- Closes #6630.
