# Design

## Decisions

### Move the group into the product rule file

The platform loads the product rules from `serverFiles.devops_cli_alerting_rules.yml`, and the requirement of the capability keeps each `devops_cli_` group there. The `PrometheusRule` object had no reader.

### The job matcher of the recording rules

`job=~"roadmap-service|roadmap-.+"` keeps the rule working when row work runs in `roadmap-<row>` pods, as the recording rules of #4562 do.

### An hourly promtool interval

A day of one-hour steps is 24 rounds, far under the round budget.

## Rejected alternatives

- List the file in `k8s/devops/kustomization.yaml`. Rejected: with no operator the object does nothing.
- Install prometheus-operator for one rule. Rejected: a second path for rules.
- A ConfigMap with the label `prometheus-rule: "true"`. Rejected: the capability keeps each `devops_cli_` group in the product file.
