# k8s-helm-deploy Specification

## ADDED Requirements

### Requirement: deploy-stack installs trivy-operator with stack infra
The stack `infra` SHALL list `aquasecurity` at `https://aquasecurity.github.io/helm-charts/` and release `trivy-operator` (`aquasecurity/trivy-operator`, namespace `trivy-system`) without a `version` key. The chart version SHALL come from the `trivy-operator` Application in `--k8s-dir`. No `trivy-operator` or `trivy-system` entry SHALL be added to Applications, manifests, or teardown namespaces.

#### Scenario: Deploy-stack tables hold aquasecurity and trivy-operator
- **WHEN** a test reads `HELM_REPOS_BY_STACK['infra']['aquasecurity']`, `HELM_RELEASES_BY_STACK['infra']`, `APPLICATIONS_BY_STACK['infra']`, `MANIFESTS_BY_STACK['infra']`, and `_teardown_namespaces`
- **THEN** `HELM_REPOS_BY_STACK['infra']['aquasecurity']` is `https://aquasecurity.github.io/helm-charts/`, `HELM_RELEASES_BY_STACK['infra']` has a `trivy-operator` entry with chart `aquasecurity/trivy-operator`, namespace `trivy-system`, and no `version` key, and the Application, manifest, and teardown tables hold neither `trivy-operator` nor `trivy-system`

#### Scenario: Release lookup uses the Application version
- **WHEN** a test writes a temporary environment tree with a `trivy-operator` Application at `targetRevision` `0.38.1` and runs `uv run devops k8s deploy-stack --stack infra --dry-run --k8s-dir <dir>`
- **THEN** the command exits 0 and its output lists version `0.38.1` for release `trivy-operator`

### Requirement: SECURITY.md records trivy-system TCP 443 egress
`SECURITY.md` SHALL hold a TCP 443 egress row from namespace `trivy-system` to `mirror.gcr.io` and the scanned image registries.

#### Scenario: Docs check accepts the egress record
- **WHEN** `uv run devops ci --check --only docs` runs and `SECURITY.md` is read
- **THEN** the docs check exits 0 and `SECURITY.md` holds a row naming `trivy-system`, `mirror.gcr.io`, and TCP 443
