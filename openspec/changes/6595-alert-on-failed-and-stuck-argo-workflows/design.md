# Design

## Decisions

### Failed: the increase, and the first sample

`increase()` does not count the first sample of a series, and the controller starts a failed series at 1. The first branch is `sum by (name) (increase(...{phase=~"Failed|Error"}[1h])) > 0`. The second branch is `sum by (name) (S unless S offset 1h) > 0`, which finds a series with no sample an hour ago. A failure older than an hour has a sample at the offset, so it does not fire.

### Group by the template name only

The scrape renames the metric label `namespace` to `exported_namespace`, and the target label `namespace` holds the namespace of the controller. No rule reads either. The controller runs with `--managed-namespace devops`, so the gauge counts only `devops`.

### Pending for 15 minutes

The mixin uses 15 minutes for its Pending rule. Upstream has no metric for the time in Pending, so a duration on the Pending count is the measurable proxy.

## Rejected alternatives

- Adopt the mixin rules. Rejected: its failure rule names no template, its Pending rule fires only above 5, and it groups by `namespace`.
- A controller-down alert. Rejected: `TargetDown` covers the target, and a second rule would send a second notice.
- kube-state-metrics custom resource state for each Workflow. Rejected: it adds a series for each Workflow, more than 480 a day.
