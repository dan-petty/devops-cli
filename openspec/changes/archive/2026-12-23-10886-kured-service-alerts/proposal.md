# Proposal: #10886

## Why
Planned node reboots by kured trigger `RoadmapServiceRestarted` and `RoadmapServiceWebhookDeliveriesFailed` even though the restarts are expected while the node drains or loses its Lease. `dan-petty/homelab#1681` is closed and exposes `kube_daemonset_annotations{daemonset="kured", namespace="kube-system"}` in Prometheus.

## What Changes
Update `RoadmapServiceRestarted` to exclude Service pods on the node named in `annotation_weave_works_kured_node_lock`. Update `RoadmapServiceWebhookDeliveriesFailed` to suppress alerts while a kured node lock was present in the last 15 minutes. Add `promtool` unit tests for both rules.

## Capabilities
- `kured-service-alerts`: suppress planned kured reboot noise on Roadmap Service alerts.

## Impact
Planned kured reboots no longer file false Roadmap Service issues. Unplanned restarts and webhook failures without a kured lock still alert immediately.

## Feasibility
Confirmed live: `dan-petty/homelab#1681` is closed, `kube_daemonset_annotations{daemonset="kured"}` is present in Prometheus, and `NodeRebooted` uses the exact same `label_replace` pattern.

## Existing Tool Considered
Uses existing `kube-state-metrics` annotations, Prometheus alerting rules, and `promtool` unit tests. No new tool is needed.
