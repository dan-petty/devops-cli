# Proposal: #4733

## Why

`devops roadmap review run` and `devops roadmap review rebuild` only write project review artifacts to a local directory, preventing maintainers from viewing weekly or version reviews directly from GitHub or the docs site.

## What Changes

- Add content store kinds `project-review`, `project-review-private`, `project-review-version`, and `project-review-version-private` in `src/devops_cli/store/kinds.py`.
- Add `store.request_timeout_seconds` (default 30s) in `StoreConfig` and pass `connect_timeout` / `read_timeout` to `BotoStoreClient`; add `; charset=utf-8` to `text/*` types in `guess_content_type`.
- Add `src/devops_cli/roadmap/project_review/publish.py`, `devops roadmap review publish <dir>`, and `--publish` / `--replace` flags on `devops roadmap review run`.
- Add `--project-review-url` to `devops docs site build` and pass `vars.PROJECT_REVIEW_URL` in `.github/workflows/pages.yml` to append an optional `Project review` nav entry to staged `.nav.yml`.

## Capabilities

- Rebuild and idempotently upload review artifacts (`index.html`, `summary.md`, `data.json`, charts) and per-repository window index pages (`index.json`, `index.html`) to `reports` or `reports-private`.
- Post or edit one bounded comment on the repository's brain tracker issue, recording outage notices cleanly.
- Expose an optional external `Project review` link in the built docs site navigation.

## Impact

- Public repositories publish under `project-review/` in `reports` and private repositories under `reports-private` with `/private/` report URLs.
- Existing unchanged windows issue zero window writes; modified windows refuse overwrite unless `--replace` is given.

## Feasibility

Verified `StoreClient`, `publish_file`, `rebuild_review`, `GitHubClient`, `is_brain_tracker_issue` constants, `stage_site`, and `.github/workflows/pages.yml`.

## Existing Tool Considered

Uses SeaweedFS via existing `devops store` (`publish_file`), `GitHubClient`, and Zensical `awesome-nav`. No new dependency added. Estimated cost: ~300 lines with tests.
