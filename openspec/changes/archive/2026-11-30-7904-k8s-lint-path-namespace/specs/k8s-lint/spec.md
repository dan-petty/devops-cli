## RENAMED Requirements
- FROM: `### Requirement: A chart render takes the destination namespace of its Application`
- TO: `### Requirement: A Kustomize render takes the destination namespace of its Application`

## MODIFIED Requirements

### Requirement: A Kustomize render takes the destination namespace of its Application
With no TARGET, `devops k8s lint` SHALL give each namespaced object of a chart render, and of a Kustomize build of a path source, that names no namespace the namespace that the destination of its Application names, as Argo CD applies it, and SHALL keep a namespace that an object names.

#### Scenario: An Application with a destination namespace
- **WHEN** `devops k8s lint` runs on a tree whose Application has the destination namespace `web`, a chart source, and a Kustomize path source with a ServiceAccount that names no namespace, a ServiceAccount of `kube-system` and a ClusterRole
- **THEN** kube-linter reads the first ServiceAccount and each namespaced chart object with no namespace in `web`, the second ServiceAccount in `kube-system`, and the ClusterRole with no namespace

#### Scenario: A destination with no namespace
- **WHEN** `devops k8s lint` runs on a tree whose Application has a destination that names no namespace
- **THEN** `helm template` runs with `--namespace default`, and kube-linter reads each object that names no namespace with none

#### Scenario: A path folder with no kustomization
- **WHEN** `devops k8s lint` runs on a tree whose path source is a folder with no kustomization
- **THEN** kube-linter reads the objects of that folder as its files name them
