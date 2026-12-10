# Tasks

## 1. Behavior

- [x] 1.1 Prove the change with commands, because no test reads a manifest (`docs/TESTING.md`)
  - Verification: `$ trivy config --ignorefile /dev/null -q --format json k8s/devops` reports KSV-0020 and KSV-0021 for the 2 workloads that keep 1000 and no KSV-0013
- [x] 1.2 Set user 10001 in the six manifests and edit `.trivyignore.yaml`
  - Verification: `$ uv run devops k8s lint k8s/devops`

## 2. Documents

- [x] 2.1 Correct `SECURITY.md`, `docs/CLUSTER.md` and ADR 0061
  - Verification: `$ uv run devops docs check`
