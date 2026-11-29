# Design

## Decisions
- Register `"aquasecurity": "https://aquasecurity.github.io/helm-charts/"` in `HELM_REPOS_BY_STACK["infra"]` (with trailing slash matching the upstream chart repository URL and `trivy-operator` Application).
- Add `{"name": "trivy-operator", "chart": "aquasecurity/trivy-operator", "namespace": "trivy-system"}` to `HELM_RELEASES_BY_STACK["infra"]` without a `version` key, so `_release_at()` reads `targetRevision` (such as `0.38.1`) and `valueFiles` from the environment tree's `trivy-operator` Application as required by `k8s-helm-deploy`.
- Leave `APPLICATIONS_BY_STACK["infra"]`, `MANIFESTS_BY_STACK["infra"]`, and `_teardown_namespaces` unchanged because the homelab Application has chart and ref sources (no path source) and owns the `trivy-system` namespace and its `NetworkPolicy` in the root kustomization.
- Record the `trivy-system` egress (`mirror.gcr.io` and scanned image registries on TCP 443) in a new `## Cluster Workload Egress` table in `SECURITY.md`, placed outside `## Dedicated Development Resources and Sandboxes` so existing table-parser invariants on the sandboxes section stay isolated.

## Rejected alternatives
- **Pinning `0.38.1` directly in `HELM_RELEASES_BY_STACK["infra"]`**: rejected because `openspec/specs/k8s-helm-deploy/spec.md` states the code holds no chart version and `_release_at()` already resolves `targetRevision` from the Application.
- **Adding `trivy-operator` to `APPLICATIONS_BY_STACK["infra"]` or `trivy-system` to `MANIFESTS_BY_STACK` / `_teardown_namespaces`**: rejected because `_path_builds` only selects `path` sources and the homelab repository owns the `trivy-system` namespace and `NetworkPolicy`.

## Security
- **Trust boundary**: Pods in `trivy-system` reach `mirror.gcr.io` (Trivy vulnerability database) and scanned image registries over TCP 443; `SECURITY.md` documents this egress explicitly.
- **Owner confirmation**: NetworkPolicy enforcement in `trivy-system` lives in the homelab repository; `devops-cli` only registers the release and records its egress.
- **Verification**: `uv run devops ci --check --only docs,k8s` verifies `SECURITY.md` formatting/paths and k8s invariants, and unit tests in `tests/commands/k8s/test_k8s.py` verify table entries without hitting external clusters.
