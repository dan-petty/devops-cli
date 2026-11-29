# Tasks

## 1. Misconfiguration Ignore

Kind: other.

- [x] 1.1 Add the 3-day `.trivyignore.yaml` entry for `DS-0002` on `src/devops_cli/roadmap/implement/harbor/Dockerfile` (#7791)
  - Verification: `$ trivy config --ignorefile .trivyignore.yaml --severity HIGH --skip-check-update --skip-dirs .venv --skip-dirs tests/fixtures .`

## 2. Checks

Kind: other.

- [x] 2.1 Verify OpenSpec, static CI checks, and Trivy suppression pass
  - Verification: `$ uv run devops openspec check && uv run devops ci --check --only lint,format,docs,openspec`

Pending a person: review the diff in tuicr (tuicr -r origin/main..HEAD).
