## REMOVED Requirements

### Requirement: Popeye reports warnings and errors over the namespace that it gets
**Reason**: Polaris replaces Popeye, which has had no release since 2025-01-28 (#7872).
**Migration**: `devops k8s audit` and `scan_polaris` run the Polaris adapter.

## ADDED Requirements

### Requirement: The Polaris adapter audits the namespace that it gets
The Polaris adapter SHALL run `polaris audit --format json --only-show-failed-tests --log-level error`, followed by `--namespace <namespace>` when it gets a namespace, and by `--context <context>` when it gets a context other than the current one. With a namespace, the parser SHALL give no finding for a resource of another namespace.

#### Scenario: A report with a resource of another namespace
- **WHEN** Polaris runs over the namespace `argocd` and reports failed checks of a Deployment and a RoleBinding of `argocd`, and of a Deployment of `cert-manager`
- **THEN** the scan ran, and the findings are the checks of the two resources of `argocd`

#### Scenario: Polaris gets no namespace
- **WHEN** the adapter runs Polaris with no namespace
- **THEN** the command names no `--namespace`, and each resource of the report gives its findings

### Requirement: Polaris reports one finding for each failed check
The parser SHALL give one finding for each check of a resource, of its pod and of each of its containers, at `k8s:<kind>/<namespace>/<name>`, followed by `/<container>` for a check of a container. A cluster-scoped resource SHALL have no `<namespace>/`. The title SHALL be `[<check ID>] <message>`, and the severity HIGH for `danger` and MEDIUM for `warning`.

#### Scenario: Checks of a resource, its pod and its container
- **WHEN** the report holds failed `warning` checks of a Deployment, of its pod and of its container, and a failed `danger` check of a RoleBinding
- **THEN** the checks of the Deployment and of its pod are MEDIUM findings at the Deployment, the check of the container is a MEDIUM finding at the container, and the check of the RoleBinding is a HIGH finding

#### Scenario: A cluster-scoped resource
- **WHEN** the report holds a failed `danger` check of a ClusterRoleBinding
- **THEN** the finding is HIGH at `k8s:ClusterRoleBinding/<name>`
