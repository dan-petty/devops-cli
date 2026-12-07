# Design

## Decisions
- Give each JSON dashboard file in `k8s/devops/dashboards/` its own `configMapGenerator` entry named `grafana-devops-cli-<file stem>` so ConfigMap size scales only with a single dashboard rather than a group.
- Keep `generatorOptions` unchanged (`disableNameSuffixHash: true`, `grafana_dashboard: "1"`, `grafana_folder: "dan-petty/devops-cli"`) and preserve each file's basename data key so the Grafana sidecar picks up every dashboard seamlessly.
- Leave migration pruning of old ConfigMaps (`grafana-devops-cli-dashboards`, `grafana-devops-cli-dashboards-2`) to Argo CD automated prune or one-time manual delete on non-Argo CD clusters after the release applies, and track environment reference updates separately in `dan-petty/homelab`.

## Rejected alternatives
- Splitting into three ConfigMaps by moving only `roadmap-service-telemetry.json`: rejected because grouped ConfigMaps hit the annotation limit again as panels are added.
- Switching client-side apply to `--server-side` or Argo CD `ServerSideApply=true` alone: rejected because `devops k8s deploy-stack` applies via `kubectl apply -k` and `--server-side` alters apply semantics for all resources.
- Introducing Grafana Operator `GrafanaDashboard` CRDs: rejected because the sidecar already loads labeled ConfigMaps cleanly.
