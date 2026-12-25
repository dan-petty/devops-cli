# Proposal

## Why

`devops argo rollouts analyze` read one error rate from Prometheus and aborted the Rollout when it could not read the value (#11306). `_fetch_metric_value` returned `None` for no `prometheus.url`, a failed request and a query with no series, and `_compare_metric(None, ...)` was `False`. A comparison with `NaN` was `False` too, and the default query divides by the request rate, so a workload with no traffic gave `NaN`. `--auto-abort` was on by default, so each of these cases changed the workload. The issue asks for a comparison with the AnalysisTemplate of Argo Rollouts first, and for the removal of the command when the AnalysisTemplate covers the need. It does: `design.md` holds the comparison.

## What Changes

- **Breaking**: `devops argo rollouts analyze` and its MCP tool `argo_rollouts_analyze` are removed, with the metric gate `evaluate_rollout_gate`, its plan, its models and its table.
- `devops argo rollouts list`, `status`, `promote`, `abort` and `restart` stay.
- The removal of a command is observable, so the change carries two spec deltas.

The change fits one pull request. The same pull request closes #11386, because both edit `src/devops_cli/commands/argo.py`.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `argo-sync-rollouts-teardown`: the requirement on a refused Rollout mutation, whose scenario described the action `abort_failed` of the gate, is replaced by one on the commands that stay.
- `configured-service-urls`: the list of clients that dial at the configured level holds no rollout metric gate.

## Impact

- Code: `src/devops_cli/argo/{__init__,argo_plans,rollouts}.py`, `src/devops_cli/commands/argo.py`, `src/devops_cli/models/argo.py`, `src/devops_cli/output/`, and the row of the tool in `CONST_MCP_EXPOSURE_TABLE`.
- Tests: the tests of the gate go with it.
- Documents: `docs/commands/argo.md` and `docs/MCP_TOOLS.md` are generated again.
- A person who measured a Rollout with the command writes an AnalysisTemplate, or runs `kubectl argo rollouts create analysisrun --from-file <template>` one time.

## Feasibility

**Premise verdict:** holds

- The path from a missing metric to the abort was read on `origin/main` at `e3fa57555`: `src/devops_cli/argo/rollouts.py:82-172` and the default `True` of `auto_abort` at `src/devops_cli/commands/argo.py:1171-1177`. The test `test_rollout_gate_metric_unavailable_fails_closed` asserted the action `aborted` for a Prometheus with no URL.
- The project cluster runs no Argo Rollouts (ADR 0068), and `git grep -n -E 'argo_rollouts_analyze|rollouts analyze'` finds no caller outside the command, its generated documents and its tests.

## Existing Tool Considered

The AnalysisTemplate and the AnalysisRun of [Argo Rollouts](https://argo-rollouts.readthedocs.io/en/stable/features/analysis/) (Apache-2.0, a CNCF project) cover the need. A Rollout exists only where the controller of Argo Rollouts runs, so the tool is present wherever the command could work.

The change deletes `_fetch_metric_value`, `_compare_metric`, `_evaluate_single_threshold`, `_resolve_gate_action`, `evaluate_rollout_gate` and `render_rollout_analysis_table` in `src/devops_cli/argo/rollouts.py`, `plan_argo_rollouts_analyze` and `resolve_prometheus_base_url` in `src/devops_cli/argo/argo_plans.py`, `RolloutMetricThreshold` and `RolloutAnalysisResult` in `src/devops_cli/models/argo.py`, and `format_argo_rollout_analysis_table` in `src/devops_cli/output/formatters/tables.py`.
