# Tasks

## 1. Renewal

Kind: configuration. Changes: `pyproject.toml`.

- [x] 1.1 Renew the entry in `pyproject.toml`
  - Verification: `$ grep -c 'Expires 2027-01-05' pyproject.toml`
  - Verification: `$ uv run devops scan report --skip bandit,trivy,kubelinter,kubeconform`

## Workflow follow-up

- Pending an agent: bump `pillow` and delete the entry on the day when a release holds the fix (#10969).
- The owner decides on or before 2027-01-03 if no release holds the fix: a later date, or another fix (#10969).
