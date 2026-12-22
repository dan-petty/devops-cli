# Proposal: #10582

## Why
Alert issues that share the same failing workload or owner Job were not linked, so each issue received separate triage, planning, and pull requests.

## What Changes
- Add `src/devops_cli/roadmap/alert_links.py` with `AlertCauseKey`, `parse_alert_labels`, `cause_key`, `find_alert_cause_match`, `link_alert_issue`, and `link_matching_alert_cause`.
- Wire `link_matching_alert_cause` into `_write_placement_updates` in `src/devops_cli/roadmap/intake/intake.py` only when existing duplicate detection finds no duplicate (`decision.possible_duplicate is None`).
- Add unit tests in `tests/roadmap/test_alert_links.py`.

## Capabilities
- `roadmap-alert-links`: Links open alert issues sharing a cause key within 24 hours.

## Impact
Duplicate alerts for the same Job or pod within 24 hours share one parent issue and receive a possible-duplicate comment.

## Feasibility
Verified against existing `incident.py` (`Labels:` line format), `intake.py` (`_write_placement_updates`), `store.job_comment`, and `store.add_sub_issue`.

## Existing Tool Considered
The alternatives check on `#10582` recorded verdict `none`; no open tool matches GitHub alert issues by namespace/workload/owner Job.
