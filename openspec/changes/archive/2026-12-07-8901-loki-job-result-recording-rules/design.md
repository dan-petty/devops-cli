# Design

## Decisions
- Define ConfigMap `loki-rules-devops-cli` under `extraObjects.loki-rules-devops-cli` (map form) so `helm upgrade` / Argo CD multi-source values files merge additional `extraObjects` entries without overwriting this ConfigMap, and `Monolithic` Loki deployments receive the ConfigMap (`templates/extra-manifests.yaml`).
- Escape `{{ or .message __line__ }}` in `line_format` for Helm `tpl` (`{{ "{{ or .message __line__ }}" }}`) so `helm template` renders valid LogQL without Go template evaluation errors.
- Keep only `roadmap_job, repo, infra, success, first_pass` on each 1-minute recording rule (`interval: 1m`), matching the label contract of `roadmap-job-grades` in `k8s/devops/monitoring/prometheus-rules-values.yaml`.

## Rejected alternatives
- **`ruler.directories` in `loki-rules-values.yaml`:** Rejected because `templates/ruler/configmap.yaml:1-2` in `grafana-community/loki` 21.6.6 skips rendering ConfigMaps when `deploymentMode: Monolithic` (`$isDistributed` is false).
- **Storing the rules only in `dan-petty/infra` or `dan-petty/homelab`:** Rejected because the rules parse the `roadmap job result:` line format defined in `src/devops_cli/roadmap/job_result.py` and feed `prometheus-rules-values.yaml` in this repository.
- **Adding a pytest that parses `loki-rules-values.yaml`:** Rejected per `docs/TESTING.md` (`#6060`, `#6080`: no test asserts values of a manifest or config file).
