## Why

`docs/roadmap/jobs.md` holds the canonical table of roadmap jobs delegated by ADR 0049, but had no row for the `review` step job shipped in #7426 (`src/devops_cli/roadmap/review_row.py`) (#9128).

## What Changes

- Add the `review` row to the jobs table in `docs/roadmap/jobs.md` naming its Job pattern (`review-<pull>-<head>` from CronJob `devops-cli-runner`), due trigger (`WatchRoundResult.review_due` / `roadmap.review.mode`), and detail reference (`src/devops_cli/roadmap/review_row.py`, `docs/ROADMAP_WORKFLOW.md`).
- Leave frozen ADRs (`docs/adr/0021-*.md`, `docs/adr/0049-*.md`) unchanged.

## Capabilities

### Modified Capabilities
- `roadmap-watch-row`: Document the `review` step job row in `docs/roadmap/jobs.md`.

## Impact

- `docs/roadmap/jobs.md`
