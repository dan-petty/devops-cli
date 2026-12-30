# Proposal: #12215

## Why
A failed row of `roadmap-sweep` writes its error only through the OpenTelemetry handler (#11827), so the pod log does not hold it. The investigation of an alert (#12183) read the pod log of a failed sweep, found the class `ci_infra` and named a CI infrastructure error as the cause. `ci_infra` is the default class for an error that no rule knows, so the class proves no cause.

## What Changes
- `src/devops_cli/ai/tasks/roadmap_alert.md`: the prompt names the query of the row error, says what `ci_infra` means, and allows `no_change` for a failed row only with the text of the error.
- `k8s/devops/monitoring/prometheus-rules-values.yaml`: the description of `ArgoWorkflowFailed` holds the same query.
- The Alerting table of `k8s/README.md` points to the query.

The change fits one pull request.

## Capabilities

### Modified Capabilities
- `roadmap-alert-investigation`: the run reads the error of a failed row.
- `argo-workflow-alerts`: the description of the failed run alert names the query.

## Impact
An investigation of a failed sweep makes one more log read. No code, setting or rule expression changes.

## Feasibility
**Premise verdict:** holds.

- `keep_going` in `src/devops_cli/roadmap/sweep.py` writes `run_part_failed` or `run_part_ended_run` with the name of the row and the repository.
- `RoadmapServiceJobsFailing` already gives this query for one row in its description.
- Rule 8 of `src/devops_cli/roadmap/failure.py` gives `ci_infra` to each failure that matches no other rule.

## Existing Tool Considered
None. The change is a text of the prompt and of the alert.
