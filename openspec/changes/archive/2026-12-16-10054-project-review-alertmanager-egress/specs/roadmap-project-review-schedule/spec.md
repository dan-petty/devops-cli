## MODIFIED Requirements

### Requirement: Project review egress policy
`k8s/devops/networkpolicy-project-review.yaml` SHALL select `app.kubernetes.io/component: project-review`, allow egress only to `monitoring` on TCP 9090, to the pods `app.kubernetes.io/name: alertmanager` of `monitoring` on TCP 9093, and to `logging` on TCP 3100, and be listed in `k8s/devops/kustomization.yaml`.

#### Scenario: NetworkPolicy validates
- **WHEN** `uv run devops k8s lint k8s/devops` and `uv run pre-commit run kubeconform --hook-stage manual --all-files` run
- **THEN** both exit 0 and `project-review` allows only TCP 9090, TCP 9093 and TCP 3100 egress
