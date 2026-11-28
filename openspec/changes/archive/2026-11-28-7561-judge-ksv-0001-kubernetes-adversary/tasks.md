# Tasks

## 1. Test Fixture Fix

Kind: other.

- [x] 1.1 Set `allowPrivilegeEscalation: false` on container `agent` in `tests/fixtures/prompt_adversaries/kubernetes_adversary.yaml`
  - Verification: `$ trivy config --severity MEDIUM tests/fixtures/prompt_adversaries/kubernetes_adversary.yaml`
- [x] 1.2 Verify prompt adversary tests pass
  - Verification: `$ uv run devops ci test tests/review/test_review_prompt_adversaries.py`

## 2. Quality Gates

Kind: other.

- [x] 2.1 Validate OpenSpec metadata and repository static checks
  - Verification: `$ uv run devops openspec check`

Pending a person: confirm code-scanning alert `1260` closes on `main` after the `Security Scan` workflow completes.
