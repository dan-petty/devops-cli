# Design

## Decisions
- `RoadmapServiceRestarted`: join `kube_pod_info` on `node` with `label_replace(kube_daemonset_annotations{daemonset="kured", namespace="kube-system"}, "node", "$1", "annotation_weave_works_kured_node_lock", ".*\"nodeID\":\"([^\"]+)\".*")` and suppress via `unless on (namespace, pod)`, matching the live `NodeRebooted` pattern.
- `RoadmapServiceWebhookDeliveriesFailed`: suppress via `unless on () max_over_time(kube_daemonset_annotations{daemonset="kured", namespace="kube-system", annotation_weave_works_kured_node_lock=~".*\"nodeID\":\".+\".*"}[15m])`, keeping `for: 0m` so non-reboot failures still alert immediately.

## Rejected alternatives
Adding a blanket `for: 15m` delay on `RoadmapServiceWebhookDeliveriesFailed` would delay real webhook outage alerts by 15 minutes even when no kured reboot is running.
