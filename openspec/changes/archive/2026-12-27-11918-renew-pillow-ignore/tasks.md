# Tasks

## 1. Renewal

Kind: configuration. Changes: `pyproject.toml`.

- [x] 1.1 Renew the entry in `pyproject.toml`
  - Verification: `$ grep -c 'Expires 2027-01-03' pyproject.toml`
  - Verification: `$ uv run devops scan report --skip bandit,trivy,kubelinter,kubeconform`

## Workflow follow-up

- The next renewal, or the bump of `pillow`, is due on or before 2027-01-01 (#10969).
