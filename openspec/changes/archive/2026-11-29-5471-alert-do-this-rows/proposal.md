# Proposal: #5471

## Why
Under `## Alerting` in `k8s/README.md`, the table holds four columns (`Alert`, `Fires when`, `For`, `Severity`) with no dedicated `Do this` column: some rows embed `Do this:` inside `Fires when`, some rely on prose at the end of `Fires when`, and rows such as `RagIngestBehind` and `RoadmapServiceJobsFailing` have no action step in that table. Following the 2026-11-26 move of Alertmanager and environment alert rules to `dan-petty/homelab`, this repository keeps the `Do this` step requirement and its pytest verification for product alerts in `k8s/devops/monitoring/prometheus-rules-values.yaml`.

## What Changes
- Add a `Do this` column (`| Alert | Fires when | For | Severity | Do this |`) to the `## Alerting` table in `k8s/README.md` and give every row a clear, non-empty `Do this` step written in ASD-STE100.
- Add pytest verification in `tests/prometheus/test_k8s_monitoring_alerting.py` asserting that every row under `## Alerting` in `k8s/README.md` (and `### Alerts` in `docs/CLUSTER.md`) has a non-empty `Do this` step, that every product alert rule in `k8s/devops/monitoring/prometheus-rules-values.yaml` has a row with a non-empty `Do this` step in those alert tables, and that unmapped or step-less alert rules fail with a clear error naming the alert.

## Capabilities
- `product-monitoring-content`

## Impact
- `k8s/README.md`: adds the `Do this` column and populates `Do this` steps for every row under `## Alerting`.
- `tests/prometheus/test_k8s_monitoring_alerting.py`: enforces non-empty `Do this` cells and complete alert-to-runbook coverage across `k8s/devops/monitoring/prometheus-rules-values.yaml`.

## Feasibility
Confirmed against `k8s/README.md` (`## Alerting`), `docs/CLUSTER.md` (`### Alerts`), `k8s/devops/monitoring/prometheus-rules-values.yaml` (49 product alerts across `serverFiles.devops_cli_alerting_rules.yml`), `docs/guidelines/sre.md` rule SRE3, and `tests/prometheus/test_k8s_monitoring_alerting.py` (`markdown-it-py` GFM table parsing). Alertmanager and environment alert rules are outside this repository per the 2026-11-26 infra move (`dan-petty/homelab#300`).

## Existing Tool Considered
None found. Existing `markdown-it-py` and `pyyaml` already installed in the repository parse the Markdown alert tables and Prometheus rule YAML; no external tool enforces this repository's `Do this` column and rule-to-runbook mapping.
