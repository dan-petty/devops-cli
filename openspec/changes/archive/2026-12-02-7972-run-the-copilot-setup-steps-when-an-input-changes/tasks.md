# Tasks

## 1. Behavior

- [x] 1.1 Add missing setup input paths and inline explanatory comments to `.github/workflows/copilot-setup-steps.yml`
  - Verification: `$ uv run devops ci --check --only actionlint,zizmor`

## 2. Documents

- [x] 2.1 Verify inline workflow records pass documentation validation
  - Verification: `$ uv run devops ci --check --only docs`
