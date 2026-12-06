# Proposal: #8833

## Why
Main failed 4 tests after #8769 and #8757, and the failure turned Tests & Coverage red on every open pull request. The alert `RoadmapServiceWebhookEventMissing` (`k8s/devops/monitoring/prometheus-rules-values.yaml`) had no row in the Alerting table of `k8s/README.md`. A comment in `tests/commands/k8s/test_k8s_rag_ingest_manifests.py` cited ADR 0015, which ADR 0059 supersedes.

## What Changes
- Add the row for `RoadmapServiceWebhookEventMissing` to the Alerting table of `k8s/README.md`.
- Change the citation in `tests/commands/k8s/test_k8s_rag_ingest_manifests.py` from ADR 0015 to ADR 0059.

## Capabilities
- None. The change adds no behavior and no spec delta (`skip_specs: true`).

## Impact
- The 4 failing tests pass again. No code, setting or manifest changes.

## Feasibility
`uv run pytest tests/invariants tests/prometheus/test_k8s_monitoring_alerting.py tests/commands/k8s/test_k8s_check.py` failed 4 tests on `a9d52e6d5` and gives 321 passed on this branch.

## Existing Tool Considered
The 4 tests are the existing check. No tool is needed.
