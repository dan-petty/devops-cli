# Proposal: #11012

## Why

Cause: the `roadmap-sweep` pod that #10978 (merged, commit 251379f65) put on a five-minute schedule reads the issue store, and its WorkflowTemplate mounts the shared ConfigMap, which names `valkey.url` of the cache Valkey `valkey-devops` with `valkey.username: sweep` (`k8s/devops/configmap.yaml:147-149`), and no `DEVOPS_CLI_VALKEY_PASSWORD` (`k8s/devops/workflowtemplate-roadmap-sweep.yaml:76-102`). Its Valkey cache tier therefore dials valkey-devops with no AUTH (`src/devops_cli/valkey/cache.py:281-293`), the command fails with `error="auth"` (`:219-231`, `:255-262`), and the breaker opens on that first failure (`DEFAULT_VALKEY_CACHE_BREAKER_FAILURES = 1`, `src/devops_cli/config/defaults.py:714`; `src/devops_cli/valkey/cache.py:107-113`). While the tier does not answer, `brain_issues._refusal` returns `BrainRead.FALLBACK` for each read (`src/devops_cli/roadmap/stores/brain_issues.py:336-342`), so every issue read of the sweep counts `devops_cli_brain_reads_total{store="issue",result="fallback"}`. The rows of the sweep read issues through `store.issue(number, fresh=True)` (`src/devops_cli/roadmap/steps/open.py:312` → `src/devops_cli/roadmap/status_sync.py:333` → `src/devops_cli/roadmap/stores/github_store.py:1294`). A healthy valkey-devops then reports a fallback share above 10% for store `issue` and the warning alert `BrainValkeyFallback` fires (`k8s/devops/monitoring/prometheus-rules-values.yaml:1433-1449`). The pod runs every five minutes (`k8s/devops/cronworkflow-roadmap-sweep.yaml:13-14`), so the share stays above 10% for the whole `for` of the alert.

The Proposed design of the issue asks the alert to count only a Valkey error, because "a read that finds no key in Valkey is a normal cache miss". That premise does not hold in this checkout. The numerator of the alert holds only `result="fallback"` (`k8s/devops/monitoring/prometheus-rules-values.yaml:1436-1440`), and a read that finds no key with a working tier counts `source`, not `fallback` (`src/devops_cli/valkey/tiered.py:148-158`). The rule also has `for: 30m`, not the 15 minutes the design names. The alert carries the right signal; the source of the signal is wrong. This change fixes the source and keeps the threshold, the `for` and the selector of the alert.

The same cause has a second form in the code. `_refusal` counts `fallback` whenever the shared tier does not answer, including a process that holds no shared tier at all, which counts an error for a cache miss and contradicts `docs/TELEMETRY.md:261` (`source` when no tier held it, `fallback` when the shared tier failed or its breaker was open). #10168 (merged, commit 4a9be0ada) gave that rule to `TieredMapping.__getitem__` and left `_refusal` behind.

## What Changes

- In `k8s/devops/workflowtemplate-roadmap-sweep.yaml` and `k8s/devops/workflowtemplate-roadmap-metrics.yaml`, set `DEVOPS_CLI_VALKEY_PASSWORD` from Secret `devops-cli` key `VALKEY_SWEEP_PASSWORD` with `optional: true`, as #10168 did for `roadmap-split`. The two pods that #10978 put on a cluster schedule and that read the brain then authenticate to valkey-devops as the `valkey.username: sweep` of the ConfigMap instead of sending commands with no AUTH. A manifest is observable, so the change carries a spec delta.
- In `src/devops_cli/roadmap/stores/brain_issues.py`, count `BrainRead.SOURCE` when the process holds no shared tier (`valkey.url` unset or the tier turned off) and `BrainRead.FALLBACK` only when the shared tier failed to build or its breaker is open, the rule that `TieredMapping.__getitem__` already applies (`src/devops_cli/valkey/tiered.py:156-157`). One helper holds that rule for both callers. `devops_cli_brain_reads_total{store="issue",result}` is observable, so the change carries a spec delta.
- Add two cases to `tests/fixtures/prometheus_rules/project_brain_tests.yaml` that pin what the alert counts: a store whose hour holds only `source` and `shared` reads does not fire `BrainValkeyFallback`, and a fallback share above 10% for 10 minutes does not fire it before `for: 30m` elapses.
- Keep the alert rule, its 10% threshold, its `for: 30m` and its selector unchanged, and keep the ACL users, the key patterns and the counter `devops_cli_valkey_cache_errors_total` unchanged.
- Fits one pull request.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `project-brain/shared-cache`: the issue cache counts `source` for a read whose process holds no shared tier, and `fallback` only when the shared tier failed to build or its breaker is open (`openspec/specs/project-brain/shared-cache/spec.md:376-381`).
- `llm-valkey`: added requirement that the two pods that read the brain under the selector of `BrainValkeyFallback` send the password of `valkey.username` to valkey-devops.

## Impact

- Changed source: `src/devops_cli/roadmap/stores/brain_issues.py`, `src/devops_cli/valkey/tiered.py`.
- Changed manifests: `k8s/devops/workflowtemplate-roadmap-sweep.yaml`, `k8s/devops/workflowtemplate-roadmap-metrics.yaml`.
- Tests: `tests/roadmap/stores/test_brain_issues.py`, `tests/fixtures/prometheus_rules/project_brain_tests.yaml`.
- No change to `k8s/devops/monitoring/prometheus-rules-values.yaml`, `k8s/devops/configmap.yaml`, `k8s/devops/roadmap-service/admissionpolicy.yaml` (which already admits `DEVOPS_CLI_VALKEY_PASSWORD` from Secret `devops-cli` key `VALKEY_SWEEP_PASSWORD`, `:340-347`, also on a WorkflowTemplate), or the network policies (the sweep pod carries `valkey-client: "true"`, `k8s/devops/workflowtemplate-roadmap-sweep.yaml:40,56`, and the default perimeter egress of namespace `devops` admits TCP 6379 to namespace `llm`).
- No new dependency, setting or command. No document changes: `docs/TELEMETRY.md:261` already states the rule the code will apply.
- Census of the affected set, from the probe line of `design.md`: five pods of the `roadmap-` jobs mount the cache configuration with no `DEVOPS_CLI_VALKEY_PASSWORD`. Two are fixed here (sweep, metrics). Three are allowlisted with a reason: `roadmap-docs`, `roadmap-usage-errors` and `roadmap-incident` read and write GitHub through the client and read no entry of the brain.

## Feasibility

**Premise verdict:** holds

The alert `BrainValkeyFallback` exists, fires by design on a `result="fallback"` share above 10% (`k8s/devops/monitoring/prometheus-rules-values.yaml:1433-1449`), and no merged change names or fixes it. The premise of the Proposed design (a cache miss counts as a fallback) does not hold, and the correction above is the cause this change fixes. The readings of the code are from this checkout. This checkout holds no cluster read and no Prometheus query, so the sweep pod's `devops_cli_valkey_cache_errors_total{job=~"roadmap-sweep.*",error="auth"}` sample and its fallback share are not re-measured here; the live check after the release is a task in `tasks.md`.

## Existing Tool Considered

The alternatives check of 2026-12-22 in the issue body found no open tool (verdict none): the work edits two manifests and one read path of our own code and builds no tool. No internal code is deleted; `design.md` names the one helper that `_refusal` and `TieredMapping.__getitem__` share after the change.
