# Proposal: #4998

## Why
Cluster installation of Trivy Operator moved to the homelab environment repository (`dan-petty/homelab#426`), leaving two `devops-cli` gaps: `devops k8s deploy-stack --stack infra` lacks the `aquasecurity` Helm repository and `trivy-operator` Helm release entry, and `SECURITY.md` does not record the TCP 443 egress of namespace `trivy-system` to the vulnerability database mirror and scanned container registries.

## What Changes
- Add `HELM_REPOS_BY_STACK["infra"]["aquasecurity"] = "https://aquasecurity.github.io/helm-charts/"` in `src/devops_cli/commands/k8s/stack_lifecycle.py`.
- Add `{"name": "trivy-operator", "chart": "aquasecurity/trivy-operator", "namespace": "trivy-system"}` (with no hardcoded `version`) to `HELM_RELEASES_BY_STACK["infra"]` in `src/devops_cli/commands/k8s/stack_lifecycle.py`.
- Add a TCP 443 egress record in `SECURITY.md` for `trivy-system` reaching `mirror.gcr.io` and scanned image registries.
- Add tests covering the `deploy-stack` table entries, `--dry-run` resolution from an Application `targetRevision`, and unchanged `APPLICATIONS_BY_STACK` / `MANIFESTS_BY_STACK` / `_teardown_namespaces`.

## Capabilities
- `k8s-helm-deploy`: Register `aquasecurity/trivy-operator` in `deploy-stack` stack `infra` and document `trivy-system` TCP 443 egress in `SECURITY.md`.

## Impact
- CLI command: `devops k8s deploy-stack --stack infra` includes `helm repo add aquasecurity https://aquasecurity.github.io/helm-charts/` and `helm upgrade --install --take-ownership trivy-operator aquasecurity/trivy-operator --version <targetRevision> --namespace trivy-system`.
- Security documentation: `SECURITY.md` gains a `## Cluster Workload Egress` table documenting `trivy-system` TCP 443 egress.
- No files under any k8s manifest tree are added or changed (`APPLICATIONS_BY_STACK`, `MANIFESTS_BY_STACK`, and `_teardown_namespaces` remain unchanged).

## Feasibility
Confirmed against `src/devops_cli/commands/k8s/stack_lifecycle.py` (`HELM_REPOS_BY_STACK`, `HELM_RELEASES_BY_STACK`, `_release_at`), `openspec/specs/k8s-helm-deploy/spec.md`, `tests/support/k8s_commands.py`, and `SECURITY.md`.

## Existing Tool Considered
Uses the existing upstream Trivy Operator Helm chart (`aquasecurity/trivy-operator`, Apache-2.0) registered through the existing `deploy-stack` table mechanism rather than writing custom image-scanning code.
