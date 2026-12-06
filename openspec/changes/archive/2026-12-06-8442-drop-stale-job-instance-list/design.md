# Design

## Decisions
- Keep the explanation of why overlapping pods sharing one `service.instance.id` cause dropped deltas (`otelcol_deltatocumulative_datapoints{error!=""}`) while pointing readers to `OTEL_RESOURCE_ATTRIBUTES` inside `k8s/devops/` manifests and ADR 0022 instead of listing CronJob templates or fixed instance IDs in prose.

## Rejected alternatives
- Re-listing current CronJob templates and fixed `service.instance.id` values: any future manifest addition or rename would immediately drift again.
