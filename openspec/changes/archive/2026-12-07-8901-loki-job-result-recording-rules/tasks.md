# Tasks

## 1. Loki recording rules manifest

Kind: other.

- [x] 1.1 Create `k8s/devops/monitoring/loki-rules-values.yaml` defining ConfigMap `loki-rules-devops-cli` (`devops-cli.yaml`) via `extraObjects.loki-rules-devops-cli` with the 1-minute Loki recording rules for the six `devops_cli:job_*` series
  - Verification: `$ helm template loki .data/agent/scratch/loki -f /workspaces/devops-cli/repos/dan-petty/infra/helm/loki/values.yaml -f k8s/devops/monitoring/loki-rules-values.yaml -s templates/extra-manifests.yaml`

## 2. Documentation and cross-references

Kind: other.

- [x] 2.1 Update comments in `src/devops_cli/roadmap/job_grade_report.py` (`RESULT_LINES`) and `k8s/devops/monitoring/prometheus-rules-values.yaml` (`roadmap-job-grades`), and document `loki-rules-values.yaml` in `k8s/README.md`
  - Verification: `$ uv run devops docs check`

Pending a person: review the diff in tuicr (tuicr -r origin/main..HEAD).
