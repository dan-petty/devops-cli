## Context

`src/devops_cli/roadmap/stores/brain_issues.py` already owns the Valkey shared tier, repository visibility guard, private-repository key removal, and telemetry counters for cached GitHub issues. Pull request entries reuse the same visibility, freshness (`DEFAULT_BRAIN_ISSUE_MAX_AGE_SECONDS`), TTL, and fallback rules in a separate key namespace.

## Goals / Non-Goals

- **Goals:**
  - Cache pull request state (`number`, `title`, `state`, `draft`, `head_ref`, `head_sha`, `labels`, `updated_at`) under `valkey:roadmap:v1:pull_request:<owner>/<name>:<number>`.
  - Write pull request state from signed webhooks before waking lanes, keeping the newest `updated_at`.
  - Serve `GitHubRoadmapStore.pull_title` from fresh entries without calling GitHub while keeping `GitHubRoadmapStore.issue(n)` returning `None` for pull requests.
  - Exclude private/unknown repositories from caching and remove pull request keys when a public repository turns private.
- **Non-Goals:**
  - Caching check-suite or check-run state.
  - Changing repository hooks or GitHub App event subscriptions.

## Decisions

- **Separate namespace in `brain_issues.py`**: Keeps visibility, removal budget, and Valkey fallback in one place while separating `valkey:roadmap:v1:pull_request:*` from `valkey:roadmap:v1:issue:*` and counting `BrainStore.PULL_REQUEST`.
- **Cache `pull_title` only**: `pull_title` is the single-PR state read used by `describe_pull`; other PR reads remain unchanged until measured.

## Risks / Trade-offs

- `_remove_private` now scans both `issue` and `pull_request` prefixes under the existing shared 5-second / 10,000-key scan budget, stopping immediately on any tier error or budget limit.
