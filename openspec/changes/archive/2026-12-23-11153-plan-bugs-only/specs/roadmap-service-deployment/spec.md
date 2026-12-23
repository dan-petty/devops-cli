## RENAMED Requirements

- FROM: `### Requirement: The Service plans and builds bug and security items only`
- TO: `### Requirement: The Service plans and builds bug items only`

## MODIFIED Requirements

### Requirement: The Service plans and builds bug items only
The ConfigMap template `k8s/devops/configmap.yaml` SHALL name `type=bug` and no other type in `roadmap.stage.filter` and in `roadmap.implement.filter`, with `status=ready` for stage and `status=ready` and `status=planned` for implement.

#### Scenario: The template is read
- **WHEN** the template is validated as settings
- **THEN** both filters name the type `bug` and no other type
