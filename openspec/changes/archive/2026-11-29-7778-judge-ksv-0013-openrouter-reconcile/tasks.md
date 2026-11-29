# Tasks

## 1. Misconfiguration Ignore

Kind: other.

- [x] 1.1 Add the 3-day `.trivyignore.yaml` entry for `KSV-0013` on `k8s/devops/cronjob-openrouter-reconcile.yaml` (#7778)
  - Verification: `$ trivy config --ignorefile .trivyignore.yaml --severity MEDIUM --skip-check-update --skip-dirs .venv --skip-dirs tests/fixtures .`

## 2. Checks

Kind: other.

- [x] 2.1 Verify OpenSpec, static CI checks, and Trivy suppression pass
  - Verification: `$ uv run devops openspec check && uv run devops ci --check --only lint,format,docs,openspec,k8s`

Pending a person: review the diff in tuicr (tuicr -r origin/main..HEAD).
