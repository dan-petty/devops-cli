## ADDED Requirements

### Requirement: Egress to the browser on TCP 3000
The policy `browser-check-client` in `k8s/devops/networkpolicy-research.yaml` SHALL admit TCP 3000 to namespace `research` from the pods of namespace `devops` with the label `app.kubernetes.io/name: devops-cli-job`, and the ingress policy of the browser server SHALL stay the control of that port.

#### Scenario: The kube-linter row accepts the policy
- **WHEN** `uv run devops ci --check --only kube-linter` runs on the policy file
- **THEN** the check exits 0
