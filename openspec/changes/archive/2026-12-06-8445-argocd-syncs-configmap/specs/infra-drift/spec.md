## MODIFIED Requirements

### Requirement: Active settings reach the renderer
`render_active_devops_configmap` SHALL pass the `infra.repos` entries of the active settings to `render_devops_configmap_content`.

#### Scenario: Deploy-stack render holds the infra repos
- **WHEN** the settings hold one infra repo at `agent_access: full` and `render_active_devops_configmap` renders `k8s/devops/configmap.yaml`
- **THEN** the rendered `devops-cli.yaml` holds an `infra.repos` list with that repo name and access level
