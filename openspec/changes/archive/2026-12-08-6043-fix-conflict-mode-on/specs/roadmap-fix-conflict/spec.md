## ADDED Requirements

### Requirement: Fix-conflict mode is on in the cluster ConfigMap
`k8s/devops/configmap.yaml` and `k8s/devops/configmap-sandbox.yaml` SHALL set `roadmap.fix_conflict.mode` to `"on"` beside `fix_checks`, with a comment citing owner decision D9 in `#5482`.

#### Scenario: The k8s validators accept the ConfigMap
- **WHEN** `kubeconform` and `kube-linter` run on `k8s/devops/configmap.yaml`
- **THEN** both exit 0 with no finding

### Requirement: Pending post-merge release verification
A person SHALL merge the pull request on or after 2026-12-12 18:28 UTC, after which an agent SHALL verify `roadmap.fix_conflict.mode` is `on` in the cluster and confirm one `on`-mode `fix_conflict` Job result line in Loki.

#### Scenario: Live mode and first conflict resolution after release
- **WHEN** the change deploys after merge on or after 2026-12-12 18:28 UTC
- **THEN** `devops config get roadmap.fix_conflict.mode` returns `on` and one `fix_conflict` Job settles a conflicting bot pull request without starting a second Job
