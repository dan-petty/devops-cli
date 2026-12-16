# Proposal: #10320

## Why

No Sloth alert opens an incident issue (#10320). Sloth gives each alert the label `sloth_severity` and no label `severity`, `burn_rate` or `events`, and `_evaluate_single_alert` of `src/devops_cli/roadmap/incident.py` reads only those three. The label `severity: critical` alone would open a P0 incident after 1 failed run of a row with few runs, because trigger 3 has no event guard. The owner decided on 2026-12-16 (a comment on #10320): the 20-event guard is in the incident job, a Sloth `page` alert files an incident only when the events of its SLO window reach `min_events`, and the Sloth alerts stay native.

## What Changes

- The step `devops roadmap step incident` takes each unsilenced alert with `sloth_severity="page"` that fired for `burn_rate_hours` or more as trigger 1 of the SRE guideline.
- Before it files, the step counts the events of the alert series in the 28-day window. It sends the total query of the Sloth spec to Prometheus, and it takes the series with the labels that the query groups by. Under `min_events`, it files nothing.
- A count that the step cannot make (no `prometheus.url`, a failed read, no spec for the `sloth_id`) fails the run after the step files the other signals.
- New option `--slo-dir` names the folder of the specs, and `--dry-run` names the Prometheus read.
- CronJob `roadmap-incident` mounts the specs from ConfigMap `devops-cli-slo-specs`, sets `DEVOPS_CLI_PROMETHEUS_URL` and reaches Prometheus on TCP 9090.
- Incident bodies also show the alert labels `row`, `sloth_service`, `sloth_slo` and `sloth_severity`.
- No alert rule changes.

The change fits one pull request.

## Capabilities

- `roadmap-incident`: modified.

## Impact

The ingress policy of namespace `monitoring` in dan-petty/homelab must admit the pods of `roadmap-incident` on TCP 9090. Without that rule, a run with a page alert older than `burn_rate_hours` files the other signals and fails.

A row that runs less often than each 30 minutes opens no incident by trigger 1: the alert of 1 failed run ends before 1 hour. Trigger 2 of the Service row `incident` (50 % of the budget used) still reads the SLO, as one sum over its rows.

## Feasibility

- `git grep -n "severity\|burn_rate" src/devops_cli/roadmap/incident.py` shows that the job reads the labels `severity`, `burn_rate` and `events`.
- `k8s/devops/monitoring/prometheus-rules-values.yaml` holds 8 Sloth alerts, and each has the one rule label `sloth_severity`.
- The step holds no checkout: the runner image of the CronJob copies only the installed package. So the specs reach the pod through a ConfigMap.

## Existing Tool Considered

- Sloth v0.16.0 renders the alerts and has no option for a least event count, and it records ratios and no event count (`slo:sli_error:ratio_rate*`).
- Prometheus counts the events: the step sends the total query of the spec with the existing `PrometheusClient`, and it reads the spec with the existing `load_slo_specs`.
- Kustomize `configMapGenerator` puts the spec files in the pod.

The change deletes no internal code.
