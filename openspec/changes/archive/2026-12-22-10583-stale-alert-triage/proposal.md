# Proposal: #10583

## Why
Triage comments on alert issues become stale when the firing Prometheus `ALERTS` series changes, causing agents to investigate the wrong pod or service.

## What Changes
- Add `SUPERSEDED_COMMENT_MARKER = "<!-- devops roadmap superseded -->"` to `src/devops_cli/roadmap/item_comments.py` and skip marked comments in `held_comments`.
- Add `src/devops_cli/roadmap/alert_triage.py` with `parse_body_alert_labels`, `query_firing_alert_series`, and `refresh_alert_triage` (queries `ALERTS{alertname="<name>",alertstate="firing"}`, filters via `allowlisted_alert_labels`, compares sorted series lists, posts one label-change comment, marks older triage comments superseded while preserving their text, and fails closed with `error_class="ci_infra"` on query failure).
- Add unit tests in `tests/roadmap/test_alert_triage.py`.

## Capabilities
- `roadmap-alert-triage`: Detects stale alert triage comments and marks them superseded.

## Impact
Agents reading an alert issue see only the current firing series and skip superseded triage comments.

## Feasibility
Verified against existing `incident.py` (`allowlisted_alert_labels`, `ALLOWED_ALERT_LABELS`) and `item_comments.py` (`held_comments`).

## Existing Tool Considered
The alternatives check on `#10583` recorded verdict `none`; no open tool reconciles live `ALERTS` labels against GitHub issue comments.
