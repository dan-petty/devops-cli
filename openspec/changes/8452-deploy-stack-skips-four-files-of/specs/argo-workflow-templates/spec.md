## MODIFIED Requirements

### Requirement: The devops stack applies both files after the charts
ConfigMap `artifact-repositories` and WorkflowTemplate `argo-artifacts-test` SHALL be resources of `k8s/devops/kustomization.yaml`. `devops k8s deploy-stack` SHALL apply ConfigMap `artifact-repositories` before the Helm step, because its kind is not one that a chart provides, and WorkflowTemplate `argo-artifacts-test` after the Helm step, because its kind comes from the chart `argo-workflows`.

#### Scenario: The deploy-stack dry run lists both files
- **WHEN** `uv run devops kustomize build k8s/devops` runs on the change, in a checkout with access to github.com
- **THEN** the command exits 0 and the build holds ConfigMap `artifact-repositories` and WorkflowTemplate `argo-artifacts-test`, and the kind rule of the requirement "The objects of a chart kind go after the Helm step" of `k8s-environment-root` puts the first before the Helm step and the second after it
