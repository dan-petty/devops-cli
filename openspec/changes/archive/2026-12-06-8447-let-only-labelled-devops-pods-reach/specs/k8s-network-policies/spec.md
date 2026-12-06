# Spec Delta

## MODIFIED Requirements

### Requirement: Egress to the browser on TCP 3000
The policy `browser-check-client` in `k8s/devops/networkpolicy-research.yaml` SHALL admit TCP 3000 to namespace `research` from the pods of namespace `devops` with the label `browser-client: "true"` only, and MUST NOT admit that port from a pod that carries no such label.

#### Scenario: The kube-linter row accepts the policy
- **WHEN** `uv run pre-commit run kube-linter --hook-stage manual --all-files` runs on the policy file
- **THEN** the check exits 0

#### Scenario: A pod with no browser client label gets no egress to the port
- **WHEN** `uv run devops k8s browser-check` runs on the cluster after Application `devops` syncs
- **THEN** the label probe pod, which carries no `browser-client` label, gets no connection to TCP 3000 of the browser Service, and the check Job pod, which carries the label, loads the public page

## ADDED Requirements

### Requirement: The roadmap Service egress to the browser server selects its pod
The policy `roadmap-service-to-browser` in `k8s/devops/networkpolicy-research.yaml` SHALL admit TCP 3000 to namespace `research` from the pods that carry the label `app.kubernetes.io/name: roadmap-service` and the label `browser-client: "true"` only.

#### Scenario: The rendered policy names the two labels
- **WHEN** `kubectl kustomize k8s/devops` renders the base on the change
- **THEN** the `podSelector` of `roadmap-service-to-browser` holds the label `app.kubernetes.io/name: roadmap-service` and the label `browser-client: "true"`

#### Scenario: The roadmap Service pod keeps its path to the browser server
- **WHEN** `uv run devops k8s browser-check` runs on the cluster after Application `devops` syncs
- **THEN** a pod of Deployment `roadmap-service` reaches TCP 3000 of the browser Service, because its pod template carries the label

### Requirement: The cluster document names the egress control of the browser server
`docs/CLUSTER.md` MUST say that the egress policies of namespace `devops` select the pods that reach the browser server, and MUST NOT say that the ingress policy of the server admits only pods with the label `browser-client`.

#### Scenario: The Access and The check bullets name the egress policies
- **WHEN** a person reads the bullets Access and The check of the section Browser server of `docs/CLUSTER.md`
- **THEN** each bullet says that the egress policies of namespace `devops` select the pods that reach TCP 3000 of the browser server, and neither bullet says that the ingress policy of the server admits only a pod with the label `browser-client`

#### Scenario: The docs check accepts the corrected document
- **WHEN** `uv run devops docs check` runs on the change
- **THEN** the check exits 0
