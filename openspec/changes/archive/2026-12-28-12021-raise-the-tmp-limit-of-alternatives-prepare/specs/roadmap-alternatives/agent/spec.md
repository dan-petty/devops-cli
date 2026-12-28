## ADDED Requirements

### Requirement: The temporary folder of prepare holds the clone
The volume at `/tmp` of phase `prepare` of WorkflowTemplate `roadmap-alternatives` SHALL have a size limit of 1Gi, so that it holds the shallow clone of each repository of the Service.

#### Scenario: The size limit in the rendered manifests
- **WHEN** `kubectl kustomize k8s/devops | yq 'select(.kind == "WorkflowTemplate" and .metadata.name == "roadmap-alternatives") | .spec.templates[].volumes[] | select(.name == "prepare-tmp") | .emptyDir.sizeLimit'` runs
- **THEN** it prints `1Gi`
