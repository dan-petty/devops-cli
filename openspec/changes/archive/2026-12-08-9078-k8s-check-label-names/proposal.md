# Proposal: #9078

## Why

`devops k8s check` reports a false finding for the dashboard `devops-roadmap-service.json` of the `dan-petty/homelab` environment tree: `queries unsent devops-cli metric(s): devops_cli_branch, devops_cli_item, devops_cli_owner, devops_cli_repo, devops_cli_worktree`. The dashboard queries no such series. Its panels read kube-state-metrics series with label names such as `label_roadmap_devops_cli_item` and `annotation_roadmap_devops_cli_branch`. `SERIES_NAME_PATTERN` (`src/devops_cli/k8s/check.py:24`) has no left boundary, so it takes the tail of each such label name as a series name. The command then exits 1 on the live tree, and its exit code is not a gate.

## What Changes

- `SERIES_NAME_PATTERN` in `src/devops_cli/k8s/check.py` matches `devops_cli_` only when no letter, digit, `_` or `:` comes before it.
- `tests/commands/k8s/test_k8s_check.py` adds a test: a label name that holds `devops_cli_` gives no finding, and an unsent `devops_cli_` series in the same dashboard still gives one.
- The requirement `Dashboard series are product series` of `k8s-environment-check` gets a scenario for a label name.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `k8s-environment-check`: a label name that holds `devops_cli_` is not a series name.

## Impact

`devops k8s check` on the `dan-petty/homelab` tree at `e4c2954` exits 0 with this change and exits 1 on `origin/main`. No other caller reads `SERIES_NAME_PATTERN`.

## Feasibility

`uv run devops k8s check --k8s-dir <homelab>/k8s` on `origin/main` (`bc3e6c4bd`) gives the finding above. The same run with the change prints `Environment tree passed all checks.` A scan of the 21 dashboards of that tree with the new pattern finds 5 `devops_cli_` series in `system-topology.json`, all sent, and none in the other dashboards.

## Existing Tool Considered

Python `re` with a negative lookbehind. No new tool. Cost: about 0.1M tokens and 30 minutes.
