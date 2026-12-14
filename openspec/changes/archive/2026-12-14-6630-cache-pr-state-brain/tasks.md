## 1. Pull request brain cache and webhook writes

- [x] 1.1 Add `BrainStore.PULL_REQUEST` and extend `WebhookPullRequest` with `title`, `draft`, `labels`, and `updated_at`.
- [x] 1.2 Add `PullRequestRecord`, `CachedPullRequest`, `pull_request_key`, `cached_pull_request`, `remember_pull_request`, `forget_pull_request`, `pull_request_from_event`, and private-repo key removal in `brain_issues.py`.
- [x] 1.3 Write signed `pull_request` webhook state (newest-wins `updated_at`) before lane wake in `webhooks.py` and wire `GitHubRoadmapStore.pull_title` to read/write the cache and emit `devops_cli_brain_cache_total`.
- [x] 1.4 Add unit tests in `tests/roadmap/stores/test_brain_pull_requests.py`.
