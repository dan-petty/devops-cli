# Proposal: #8901

## Why
`k8s/devops/monitoring/prometheus-rules-values.yaml` (`roadmap-job-grades`, `#5172`) aggregates six 1-minute series (`devops_cli:job_attempts:count1m`, `devops_cli:job_tokens:sum1m`, `devops_cli:job_seconds:sum1m`, `devops_cli:job_cost_usd_micros:sum1m`, `devops_cli:job_model_calls:sum1m`, and `devops_cli:job_gh_requests:sum1m`), grouped by `roadmap_job`, `repo`, `infra`, `success`, and `first_pass`. Today no Loki recording rule produces these series (#8901).

## What Changes
- Add `k8s/devops/monitoring/loki-rules-values.yaml` for the `grafana-community/loki` Helm chart (`21.6.6`), defining ConfigMap `loki-rules-devops-cli` (`devops-cli.yaml`) via `extraObjects` (map key `loki-rules-devops-cli`) with one 1-minute Loki recording rule group (`roadmap-job-results`) emitting the six series from `RESULT_LINES`.
- Update the comment above `RESULT_LINES` in `src/devops_cli/roadmap/job_grade_report.py` and the comment in `k8s/devops/monitoring/prometheus-rules-values.yaml` to name `k8s/devops/monitoring/loki-rules-values.yaml`.
- Document `k8s/devops/monitoring/loki-rules-values.yaml` in `k8s/README.md` beside `prometheus-rules-values.yaml`.
- Observable manifest addition: carries a spec delta under `prometheus-job-grades`.

## Capabilities
- `prometheus-job-grades`: Add `Loki 1-minute recording rules for roadmap job result lines`.

## Impact
- `k8s/devops/monitoring/loki-rules-values.yaml`, `k8s/devops/monitoring/prometheus-rules-values.yaml`
- `src/devops_cli/roadmap/job_grade_report.py`, `k8s/README.md`
- Fits one pull request.

## Feasibility
Confirmed against `grafana-community/loki` chart `21.6.6`, `dan-petty/infra/helm/loki/values.yaml`, and `src/devops_cli/roadmap/job_result.py`:
- `templates/ruler/configmap.yaml:1-2` in `grafana-community/loki` `21.6.6` renders `ruler.directories` ConfigMaps only when `$isDistributed` is true, whereas `deploymentMode: Monolithic` in `infra/helm/loki/values.yaml:7` does not render them.
- `templates/extra-manifests.yaml:1-15` accepts a map in `.Values.extraObjects` and passes each entry through `tpl (toYaml .) $`.
- `src/devops_cli/roadmap/job_result.py:571-583` emits `job=`, `repo=`, `success=`, `infra=`, `first_pass=`, and numeric count fields followed by `version=`.

## Existing Tool Considered
Loki ruler and its LogQL recording rules (`https://grafana.com/docs/loki/latest/alert/`), rendered via the `grafana-community/loki` Helm chart's `extraObjects` mechanism. No custom controller or script is added.
