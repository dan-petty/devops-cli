## ADDED Requirements

### Requirement: Review row in the jobs table

The jobs table in `docs/roadmap/jobs.md` SHALL include a `review` row naming its Job pattern (`review-<pull>-<head>` from CronJob `devops-cli-runner`), due trigger (`WatchRoundResult.review_due`), mode setting (`roadmap.review.mode`), and detail reference (`src/devops_cli/roadmap/review_row.py`, `docs/ROADMAP_WORKFLOW.md`).

#### Scenario: The review row is present in docs/roadmap/jobs.md
- **WHEN** `git grep -n '^| review ' -- docs/roadmap/jobs.md` runs
- **THEN** the matched row names `review-<pull>-<head>`, `devops-cli-runner`, `WatchRoundResult.review_due`, and `roadmap.review.mode`
