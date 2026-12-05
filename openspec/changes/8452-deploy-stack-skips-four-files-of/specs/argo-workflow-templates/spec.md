## MODIFIED Requirements

### Requirement: The devops stack applies both files after the charts
ConfigMap `artifact-repositories` and WorkflowTemplate `argo-artifacts-test` SHALL be resources of `k8s/devops/kustomization.yaml`. `devops k8s deploy-stack` SHALL apply ConfigMap `artifact-repositories` before the Helm step, because its kind is not one that a chart provides, and WorkflowTemplate `argo-artifacts-test` after the Helm step, because its kind comes from the chart `argo-workflows`.

#### Scenario: The deploy-stack dry run lists both files
- **WHEN** `uv run devops k8s deploy-stack --stack devops --dry-run` runs on the change
- **THEN** the command exits 0, `details.product_base.before_helm` holds the object of `artifact-repositories.yaml`, and `details.product_base.after_helm` holds the object of `workflowtemplate-argo-artifacts-test.yaml`
