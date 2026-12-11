# Design: Read runs in flight from roadmap pods (#8374)

## Decisions

- Query `kube_pod_labels{namespace="devops",label_app_kubernetes_io_component=~"roadmap-.+"}` filtered with `and on (pod) (kube_pod_status_phase{namespace="devops",phase="Running"} == 1)` so both Service Jobs and Argo Workflow pods are counted.
- Build `repo` via `label_join` over `label_roadmap_devops_cli_owner` and `label_roadmap_devops_cli_repo` separated by `/`, then rewrite `/` to `all` via `label_replace` so workflow pods without repository labels remain visible.
- Sum by `(label_app_kubernetes_io_component, repo)` to drop high-cardinality pod and item labels.
