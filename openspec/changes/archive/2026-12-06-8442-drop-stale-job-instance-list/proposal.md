# Proposal: #8442

## Why
`src/devops_cli/docs/generator.py` writes an outdated statement in `docs/TELEMETRY.md` claiming `"Both CronJob templates set service.instance.id=devops-cli-job"`. After #5739 and #7167, more than two CronJob manifests exist and set distinct `service.instance.id` values in `k8s/devops/`. Prose workload lists become wrong whenever manifests change.

## What Changes
- Replace the hardcoded CronJob template and `service.instance.id=devops-cli-job` prose in `src/devops_cli/docs/generator.py` (`generate_telemetry_docs`) with the general concurrency rule (pods that run at the same time need different `service.instance.id` values to avoid overlapping deltas) and point to `OTEL_RESOURCE_ATTRIBUTES` in manifests under `k8s/devops/` (and ADR 0022 for Service job names).
- Regenerate `docs/TELEMETRY.md` via `uv run devops docs generate`.
- Add a regression test in `tests/docs/test_docs.py` asserting the rule and manifest reference appear while `Both CronJob templates`, `cronjob`, and `devops-cli-job` are absent.

## Capabilities
- `metric-instruments`: Ensure `DocGenerator.generate_telemetry_docs()` states the `service.instance.id` concurrency rule and points to `k8s/devops/` manifests rather than listing stale CronJob workloads.

## Impact
- `src/devops_cli/docs/generator.py`
- `docs/TELEMETRY.md`
- `tests/docs/test_docs.py`

## Feasibility
Confirmed in `src/devops_cli/docs/generator.py` (lines 1333-1337) and `docs/TELEMETRY.md` (lines 46-49).

## Existing Tool Considered
Alternatives check recorded `not-applicable`; no external tool replaces regenerating `docs/TELEMETRY.md` via `DocGenerator` and validating it with `uv run devops docs check`.
