# Design

## Decisions

- **Run after `assets`**: Placing `review-link` after `assets` ensures `publishedAt` is already populated and a failed link update never blocks publication or leaves the release a draft.
- **Re-use UTC ISO week format**: Convert `publishedAt` to UTC and compute `{year}-W{week:02d}` using `datetime.isocalendar()` to match `src/devops_cli/roadmap/project_review/window.py`.
- **Replace all marked lines**: Strip any existing line containing `<!-- devops-project-review -->` before appending the new line so reruns and base URL changes remain idempotent.
- **Gate on repository variable**: `vars.PROJECT_REVIEW_URL != ''` skips the job cleanly until `#4733` publishes the first review and an agent configures `PROJECT_REVIEW_URL`.

## Rejected alternatives

- **Pre-publish step inside `assets`**: Draft releases lack `publishedAt`, and link failures would block release publication.
- **Shell `date -u +%G-W%V`**: Duplicates week logic in shell where offline Python unit tests cannot cover it.
- **Hand-editing `.github/workflows/release.yml`**: Managed by `dan-petty/github-workflows` template and lacks the `assets` job.
