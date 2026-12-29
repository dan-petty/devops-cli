## ADDED Requirements

### Requirement: Non-Throttling CPU Limits for Roadmap Batch Containers
The `k8s/devops/` manifests SHALL set `limits.cpu: "4"` on `publish` (`workflowtemplate-roadmap-implement.yaml`, `runner-sizes/base/cronjob-runner.yaml`, `workflowtemplate-roadmap-resolve.yaml`) and `prepare` (`runner-sizes/base/cronjob-runner.yaml`, `workflowtemplate-roadmap-resolve.yaml`), and `limits.cpu: "2"` on `clone` (`cronjob-research-sweep.yaml`) and `roadmap-incident` (`cronjob-roadmap-incident.yaml`), leaving `requests.cpu` unchanged.

#### Scenario: Rendered product base passes lint, schema, and Argo checks
- **WHEN** `uv run devops k8s lint k8s/devops`, `kubeconform`, and `argo lint --offline` run on `k8s/devops/`
- **THEN** all checks exit 0 and each updated container renders its raised CPU limit
