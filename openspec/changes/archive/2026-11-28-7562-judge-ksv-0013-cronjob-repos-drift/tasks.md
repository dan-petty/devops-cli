# Tasks

## 1. Ignore Entry

Kind: other.

- [x] 1.1 Add the dated `KSV-0013` ignore entry for `k8s/devops/cronjob-repos-drift.yaml` (`expired_at: 2026-12-01`) to `.trivyignore.yaml`
  - Verification: `$ uv run devops scan report --scanner trivy-config`

## 2. Quality Gates

Kind: other.

- [x] 2.1 Validate OpenSpec metadata and repository static checks
  - Verification: `$ uv run devops openspec check`

Pending a person: confirm code-scanning alert 1188 closes on `main` after the `Security Scan` workflow completes.
