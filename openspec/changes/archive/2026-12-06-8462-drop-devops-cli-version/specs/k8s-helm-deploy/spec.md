## MODIFIED Requirements

### Requirement: deploy-stack installs the store with stack infra
`devops k8s deploy-stack --stack infra` SHALL add the chart repository `seaweedfs-operator`, SHALL install release `seaweedfs-operator` into namespace `object-store` after release `cert-manager`, and SHALL apply `object-store` as the sole post-Helm path of `POST_HELM_BY_STACK["infra"]` after the charts (without requiring `argo-workflows/workflowtemplate-version.yaml`). No other stack SHALL list the release.

#### Scenario: The stack tables
- **WHEN** a test reads `HELM_REPOS_BY_STACK`, `HELM_RELEASES_BY_STACK` and `POST_HELM_BY_STACK`
- **THEN** stack `infra` holds the repository, the release in `object-store` after `cert-manager`, and `POST_HELM_BY_STACK["infra"]` equals `(Path("object-store"),)` with no `workflowtemplate-version.yaml`, and no other stack holds the release
