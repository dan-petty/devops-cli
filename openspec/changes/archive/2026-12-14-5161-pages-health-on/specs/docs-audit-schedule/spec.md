## MODIFIED Requirements

### Requirement: Daily pages-health and weekly docs-audit CronWorkflows
`k8s/devops/cronworkflow-roadmap-pages-health.yaml` and `k8s/devops/cronworkflow-roadmap-docs-audit.yaml` SHALL schedule `roadmap-docs` daily (`pages-health`) and weekly (`docs-audit`), while `k8s/devops/configmap.yaml` and `k8s/devops/configmap-sandbox.yaml` set `roadmap.pages_health.mode` to `on` and keep `roadmap.docs_audit.mode` in `plan`.

#### Scenario: Manifests and ConfigMap mode defaults validate
- **WHEN** `kubeconform`, `kube-linter`, and stack manifest tests run
- **THEN** all exit 0, `roadmap.pages_health.mode` equals `on`, and `roadmap.docs_audit.mode` equals `plan`
