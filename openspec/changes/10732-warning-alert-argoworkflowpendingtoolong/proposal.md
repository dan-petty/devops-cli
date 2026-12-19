# Proposal: #10732

## Why

The warning alert `ArgoWorkflowPendingTooLong` fires when a Workflow of `devops` stays in the phase `Pending` for 15 minutes (`k8s/devops/monitoring/prometheus-rules-values.yaml:839-846`). Issue #10732 reports the alert active for 21 minutes on 2026-12-19, with 1 Workflow Pending. The alert is quiet at the start of this run, but its cause stays.

Cause: a Workflow queued on a mutex or a semaphore stays in the phase `Pending` while the running Workflow holds it, and the wait does not count toward its `activeDeadlineSeconds` (`k8s/README.md:120`, `k8s/README.md:170`). The running `branch-gate` Workflow can hold mutex `branch-gate` for up to its 900 s `activeDeadlineSeconds` (`k8s/devops/workflowtemplate-branch-gate.yaml:77-79`, `k8s/devops/workflowtemplate-branch-gate.yaml:89`), so the 15-minute `for` of `ArgoWorkflowPendingTooLong` fires on that serialization.

## What Changes

- The rule `ArgoWorkflowPendingTooLong` in `k8s/devops/monitoring/prometheus-rules-values.yaml` keeps its expression `sum(argo_workflows_gauge{phase="Pending"}) > 0`, name, severity `warning` and labels, and changes `for` from `15m` to `30m`. Its `summary` and `description` name 30 minutes. A comment above the rule states the 30-minute wait and the mutex wait that it covers (#10732).
- `tests/fixtures/prometheus_rules/argo_workflows_tests.yaml` changes its Pending cases: the alert fires for a Pending count above 0 for 30 minutes, stays quiet at `eval_time: 25m`, stays quiet for a Pending count that lasts 15 minutes, and stays quiet when the count falls to 0 within 30 minutes. The expected annotations name 30 minutes. The header comment names 30 minutes.
- The `ArgoWorkflowPendingTooLong` row of the Alerting table in `k8s/README.md` states 30 minutes in its description cell and `30m` in its `For` cell. The `Do this` cell stays.
- The capability `argo-workflow-alerts` renames its requirement to `A Workflow Pending for 30 minutes warns` and states the 30-minute threshold, its annotations and the live rule check after the release.
- The alert rule and its annotations are observable behavior of the monitoring stack, so the change carries a spec delta to `argo-workflow-alerts`. No source code, setting, dependency or manifest outside the rule values changes. The change fits one pull request.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `argo-workflow-alerts`: `ArgoWorkflowPendingTooLong` fires when a Workflow stays Pending for 30 minutes and not when it stays Pending for 15 minutes, and its annotations name 30 minutes.

## Impact

- Changed rule: `k8s/devops/monitoring/prometheus-rules-values.yaml`.
- Changed test fixture: `tests/fixtures/prometheus_rules/argo_workflows_tests.yaml`.
- Changed document: `k8s/README.md`, the Alerting table.
- Changed capability: `argo-workflow-alerts`.
- No change to the expression `sum(argo_workflows_gauge{phase="Pending"}) > 0`, the alert name, the severity, the selectors, the recording rule `devops_cli:roadmap_pending_work:sum`, the mutexes, the semaphores or the Workflow templates. Argo CD syncs the Prometheus Application with the new values after merge.

## Feasibility

**Premise verdict:** holds

- The rule `ArgoWorkflowPendingTooLong` exists in group `argo-workflows` at `k8s/devops/monitoring/prometheus-rules-values.yaml:839-846`, with `for: 15m` at `:841` and annotations that name 15 minutes at `:845-846`. Its fixture cases are at `tests/fixtures/prometheus_rules/argo_workflows_tests.yaml:66-96`, the requirement is at `openspec/specs/argo-workflow-alerts/spec.md:24-33`, and the Alerting row is at `k8s/README.md:330`.
- A Workflow queued on a mutex stays in the phase `Pending` while the running Workflow holds the mutex, and the wait does not count toward its `activeDeadlineSeconds`: `k8s/README.md:120` and `k8s/README.md:170` record both. `WorkflowTemplate` `branch-gate` holds mutex `branch-gate` at `k8s/devops/workflowtemplate-branch-gate.yaml:77-79` and sets `activeDeadlineSeconds: 900` at `:89`.
- `promtool --version` prints `promtool, version 3.17.0 (branch: HEAD, revision 09044a3c117f4690a75518ae0ef591a9c7181939)`. A scratch fixture in `/tmp` with `for: 30m` and the planned cases ran with `promtool test rules` and printed `SUCCESS`: the alert fires with the 30-minute annotations at `eval_time: 45m` for values `0x5 2x60`, does not fire at `eval_time: 25m`, and does not fire for `0x2 1x15 0x30` at `eval_time: 17m` and `45m`.
- The repository check `uv run pytest -n 4 tests/prometheus/test_k8s_monitoring_alerting.py` passed 90 tests in 130.11 s on this tree. The literal `promtool test rules tests/fixtures/prometheus_rules/argo_workflows_tests.yaml` cannot run alone: its `rule_files` entry `argo_workflows.rules.yaml` is written into a temporary folder by the pytest test, and the command prints `WARNING: no file match pattern .../argo_workflows.rules.yaml`. The tasks therefore use the pytest command.
- `uv run pre-commit run pint --hook-stage manual --all-files` printed `pint (product alert rules) ... Passed`, and `uv run devops docs check` printed `✓ All documentation files are up to date.`.
- Counts: `ls openspec/changes/*/specs/argo-workflow-alerts/spec.md` gives 0 files, so no other active change holds a delta of `argo-workflow-alerts`; `grep -c "^### Requirement:" openspec/specs/argo-workflow-alerts/spec.md` gives 3 requirements, under the limit of 80. `git grep -l ArgoWorkflowPendingTooLong -- openspec/changes/archive` lists 3 files, all in `openspec/changes/archive/2026-12-07-6595-alert-on-failed-and-stuck-argo-workflows/`, which added the rule. No merged change names the alert in the issue data, and the rule is present on this tree. The premise holds.

## Existing Tool Considered

The alternatives check of 2026-12-19 in the body of #10732 gives verdict `none`: its searches found no open, maintained tool or library that detects an Argo Workflow stuck in the phase Pending, and the alert is a custom Prometheus rule that the project already maintains. The change uses the existing stack: the Prometheus rule in `k8s/devops/monitoring/prometheus-rules-values.yaml`, the promtool 3.17.0 unit tests through `tests/prometheus/test_k8s_monitoring_alerting.py`, and the `pint` hook. It builds no tool and adds no dependency; it edits one rule, its fixture and one document. Written cost of the build, keep and fix: none, because the change adds no tool to keep. Elapsed time: under 30 minutes, about 3,000 tokens. Internal code deleted: none.
