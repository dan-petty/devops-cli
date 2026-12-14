# Tasks

## 1. Adopt `dan-petty/github-workflows` `v0.19.0`

Kind: workflows. Changes: `.github/gitleaks-private-data.toml`, `.copier-answers.yml`, `.github/labels.yml`, `.github/workflows/labels.yml`, `.github/workflows/private-data.yml`, `.github/workflows/release.yml`, `github/repository.yaml`.

- [x] 1.1 Add `.github/gitleaks-private-data.toml` and run `copier update --vcs-ref v0.19.0 --skip-answered --defaults --data gitleaks_config=.github/gitleaks-private-data.toml --data pre_commit_workflow=false`.
  - Verification: `$ actionlint && zizmor --offline .github/` exits 0
  - Verification: `$ uv run pytest -n 0 tests/invariants/test_workflow_contracts.py tests/research/test_inventory_repository.py` exits 0
  - Verification: `$ uv run devops docs check` exits 0
