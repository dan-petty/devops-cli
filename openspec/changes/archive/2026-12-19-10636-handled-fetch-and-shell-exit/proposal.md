# Proposal: #10636

## Why

`fetch_page` has 24 errors a day: a failed fetch (`page_fetch_failed`) matches no token and counts as `exit_nonzero`, and the per-item limit counts as `refused`. `shell` has 105 `exit_nonzero` errors a day, and `_shell_outcome` counts every exit other than 0, but `grep`, `rg`, `test` and `diff` exit 1 for no match or a difference, which is an answer. These are outcomes of normal work.

## What Changes

- Add the error classes `fetch_failed` and `fetch_limit`. A failed fetch and the fetch limit use them.
- `_shell_outcome` takes the command class: exit 1 of `grep`, `rg`, `test` and `diff` is `empty`; exit 2 or more stays `error`. `diff` joins the fixed command class list.
- `RoadmapToolErrorsRise` leaves out the classes `index_unavailable`, `fetch_failed` and `fetch_limit` in its four numerator selectors. A promtool case proves it.
- Fits one pull request with #10634, #10635 and #10636, which touch the same files.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `roadmap-tool-errors`

## Impact

- Changed source: `src/devops_cli/roadmap/agent_run.py`, `src/devops_cli/roadmap/page_fetch.py`, `src/devops_cli/roadmap/tool_metrics.py`, `src/devops_cli/telemetry/instruments.py`, `k8s/devops/monitoring/prometheus-rules-values.yaml`, `tests/fixtures/prometheus_rules/roadmap_service_tools_tests.yaml`, `docs/TELEMETRY.md`, `docs/CLUSTER.md`.
- Tests: tests/roadmap/test_roadmap_page_fetch.py, tests/roadmap/test_roadmap_tool_error_classes.py.

## Feasibility

The tool metrics already read the outcome and class from the answer metadata (`_outcome_of` and `_error_class_of` in `src/devops_cli/roadmap/agent_run.py`), so no new hook is needed.

## Existing Tool Considered

No open tool covers the closed error classes of this project. The change edits existing code and adds no module. Cost: about 20,000 tokens and 1 hour. Internal code deleted: none.
