# Spec Delta

## ADDED Requirements

### Requirement: deploy-stack reports a failed manifest apply
`devops k8s deploy-stack` SHALL record each `kubectl apply` of a manifest file that exits non-zero with the manifest name and the error text, SHALL continue with the other steps, SHALL omit the `deployed` success line, and SHALL exit 1 when any step failed.

#### Scenario: A manifest apply fails
- **WHEN** a process double answers exit code 1 with stderr `admission denied` for `kubectl apply -f <manifest>` of a stack manifest during `devops k8s deploy-stack`
- **THEN** the output names the manifest and `admission denied`, omits `Kubernetes stack (...) deployed.`, and the command exits 1

#### Scenario: A rendered manifest apply fails
- **WHEN** a domain template renders a stack manifest, the process double answers exit code 1 with stderr `invalid template` for `kubectl apply -f -` with the rendered text during `devops k8s deploy-stack`
- **THEN** the output names the manifest and `invalid template`, omits `Kubernetes stack (...) deployed.`, and the command exits 1

### Requirement: deploy-stack reports a failed Helm release install
`devops k8s deploy-stack` SHALL record each `helm upgrade --install` that exits non-zero with the release name and the error text, SHALL continue with the remaining releases and steps, SHALL omit the `deployed` success line, and SHALL exit 1 when any step failed.

#### Scenario: A Helm release install fails
- **WHEN** a process double answers exit code 1 with stderr `release failed` for `helm upgrade --install` of release `loki` during `devops k8s deploy-stack`
- **THEN** the output names `loki` and `release failed`, omits `loki installed` and `Kubernetes stack (...) deployed.`, and the command exits 1

### Requirement: teardown-stack reports failed deletes
`devops k8s teardown-stack` SHALL record each `kubectl delete` of a rendered ConfigMap, the stack kustomization, a namespace, or a manifest that exits non-zero with the step and error text, SHALL continue with the remaining steps, SHALL omit the `torn down` success line, and SHALL exit 1 when any step failed.

#### Scenario: A rendered ConfigMap delete fails
- **WHEN** a process double answers exit code 1 with stderr `configmap locked` for `kubectl delete configmap devops/devops-cli-config --ignore-not-found` during `devops k8s teardown-stack --stack devops`
- **THEN** the output names `ConfigMap devops/devops-cli-config` and `configmap locked`, omits `Kubernetes stack (devops) torn down.`, and the command exits 1

#### Scenario: The stack kustomization delete fails
- **WHEN** a process double answers exit code 1 with stderr `kustomization locked` for `kubectl delete -k <root>` during `devops k8s teardown-stack --stack all`
- **THEN** the output names the stack kustomization and `kustomization locked`, omits `Kubernetes stack (all) torn down.`, and the command exits 1

#### Scenario: A namespace delete fails
- **WHEN** a process double answers exit code 1 with stderr `namespace locked` for `kubectl delete namespace argocd --ignore-not-found` during `devops k8s teardown-stack --stack infra`
- **THEN** the output names `namespace argocd` and `namespace locked`, omits `Kubernetes stack (infra) torn down.`, and the command exits 1

#### Scenario: A manifest delete fails
- **WHEN** a process double answers exit code 1 with stderr `manifest locked` for `kubectl delete -f <manifest>` of a stack manifest during `devops k8s teardown-stack`
- **THEN** the output names the manifest and `manifest locked`, omits `Kubernetes stack (...) torn down.`, and the command exits 1

### Requirement: teardown-stack reports a failed Helm release uninstall
`devops k8s teardown-stack` SHALL record each `helm uninstall` that exits non-zero with the release name and the error text, SHALL continue with the remaining releases and deletes, SHALL omit the `torn down` success line, and SHALL exit 1 when any step failed.

#### Scenario: A Helm release uninstall fails
- **WHEN** a process double answers exit code 1 with stderr `uninstall refused` for `helm uninstall loki` during `devops k8s teardown-stack --stack logging`
- **THEN** the output names `loki` and `uninstall refused`, omits `Kubernetes stack (logging) torn down.`, and the command exits 1

### Requirement: A failed stack step does not stop later steps
`devops k8s deploy-stack` and `devops k8s teardown-stack` SHALL continue with the remaining manifest applies, Helm installs, deletes and Helm uninstalls after a step exits non-zero, and SHALL collect every failed step of the run.

#### Scenario: A failed manifest apply does not stop the next manifest apply
- **WHEN** a process double answers exit code 1 for a first manifest apply and exit code 0 for a second manifest apply in one `devops k8s deploy-stack` run
- **THEN** the command runs the second manifest apply and names only the first apply as failed

#### Scenario: A failed delete does not stop the later teardown steps
- **WHEN** a process double answers exit code 1 for a rendered ConfigMap delete in one `devops k8s teardown-stack` run
- **THEN** the command still runs the remaining manifest deletes, Helm uninstalls and namespace deletes

#### Scenario: A failed uninstall does not stop the next uninstall
- **WHEN** a process double answers exit code 1 for the first `helm uninstall` and exit code 0 for the next `helm uninstall` in one `devops k8s teardown-stack` run
- **THEN** the command runs the next uninstall and names only the first release as failed

### Requirement: An ignore-not-found delete of an absent object is no failure
`devops k8s teardown-stack` SHALL treat exit code 0 from a `kubectl delete --ignore-not-found` of an absent object as no failure.

#### Scenario: A delete with ignore-not-found finds no object
- **WHEN** a process double answers exit code 0 for each `kubectl delete --ignore-not-found` step during `devops k8s teardown-stack` and no other step fails
- **THEN** the output holds no failure line, holds `Kubernetes stack (...) torn down.`, and the command exits 0
