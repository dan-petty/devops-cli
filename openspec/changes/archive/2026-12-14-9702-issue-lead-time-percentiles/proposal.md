# Proposal: #9702 — Report issue lead time percentiles in the review

## Why

The project review catalog gives the median lead time of merged pull requests (`listing.lead_time_median`) and the count of closed issues (`listing.issues_closed`), with no flow percentile for issues. `get_item_age_metrics` reports the oldest open item in each phase, but no metric indicates when an open item is older than most completed issues.

## What Changes

- Add `listing.issue_lead_time_p50` and `listing.issue_lead_time_p85` to `src/devops_cli/roadmap/project_review/catalog.yaml`, sharing the existing `repos/{repo}/issues?state=all` listing read.
- Keep optional `created_at` and `closed_at` on `Item` (`src/devops_cli/roadmap/stores/store.py`) and copy them in `item_of`.
- Add `nearest_rank_percentile` and compute the 7-day completed-issue lead-time p85 in `get_item_age_metrics` (`src/devops_cli/github/metrics.py`) without sending any new GitHub request.
- Count aging open items per phase (`age > p85`), declare `ROADMAP_AGING_ITEMS` (`devops_cli_roadmap_aging_items`) in `src/devops_cli/telemetry/instruments.py`, emit it in `_emit_item_phases` (omitting it when the last 7 days hold no completed issue), and regenerate `docs/TELEMETRY.md`.
- Add the glossary term `Issue lead time` to `CONTEXT.md`.

## Capabilities

### Modified Capabilities

- `roadmap-project-review`: adds `listing.issue_lead_time_p50` and `listing.issue_lead_time_p85` computed by nearest rank over completed issues in the window.
- `roadmap-phases`: counts open items older than the 7-day completed-issue lead time p85 as aging per phase and emits `devops_cli_roadmap_aging_items`.
