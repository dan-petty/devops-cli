# Design: Scheduled and on-demand project review Workflow

## Context

Argo Workflows v4 runs scheduled roadmap jobs in namespace `devops` (ADR 0052). `devops roadmap review run` reads git facts from the local checkout and catalog facts from GitHub, Prometheus, Loki, and OpenSpec, then publishes artifacts and updates `<repo>/index.json` in `reports` or `reports-private`.

## Goals / Non-Goals

- **Goals**:
  - Select missing complete ISO weeks per repository from `<repo>/index.json` starting at the older of 30 days ago and the oldest index entry, never selecting the current incomplete ISO week.
  - Cap each run to `roadmap.project_review.due_limit` (default 3) reviews, each bounded by `roadmap.project_review.review_timeout_seconds` (default 480 s), so `3 * 480 + 300 = 1740 s < 1800 s` `activeDeadlineSeconds` (ADR 0048).
  - Route empty `window` to `devops roadmap review due --run` and non-empty `window` (`A..B`) to `devops roadmap review due --run --window A..B --repo OWNER/NAME`.
  - Allow egress from `project-review` pods only to `monitoring:9090` and `logging:3100` in `networkpolicy-project-review.yaml`.
- **Non-Goals**:
  - Changing the review catalog, narrative prompt, or S3 publish layout.

## Decisions

### Decision: Reuse Argo Workflows (in-use, Apache-2.0)

Argo Workflows handles the hourly schedule (`schedules: ["7 * * * *"]`, `timezone: UTC`, `startingDeadlineSeconds: 3600`, `concurrencyPolicy: Forbid`), mutex (`spec.synchronization.mutexes`), `activeDeadlineSeconds: 1800`, `podGC`, `ttlStrategy`, and `when` branching. Custom Python code is limited to due ISO-week selection and the capped clone-and-run loop (~150 lines plus tests).

### Decision: Full clone per target repository in temporary directory

`devops roadmap review run` reads commit history and release tags from the checkout, so `due` performs a full `git clone` (without `--depth`) into a temporary directory under `/tmp` and reuses one clone per repository during a run.

## Risks / Trade-offs

- **Risk**: Multiple due weeks across repositories could exceed the 1,800 s Workflow deadline.
  - **Mitigation**: Hard ceilings on `due_limit` and `review_timeout_seconds` plus per-review subprocess timeout keep execution under 1,800 s, leaving remaining weeks for the next hourly run.
