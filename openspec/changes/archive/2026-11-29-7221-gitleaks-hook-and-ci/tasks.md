# Tasks: Run gitleaks in the commit hook and in CI

- [x] Add `.gitleaks.toml` extending default rules with allowlisted test/fixture/spec paths.
- [x] Add local `gitleaks` pre-commit hook to `.pre-commit-config.yaml`.
- [x] Install `gitleaks` via `devtools-commands` and scan the pull request range in `Static Analysis` of `.github/workflows/ci.yml`, and update `src/devops_cli/roadmap/runner_tools.py`.
- [x] Prove staged secret detection fails (`exit 1`) and allowlisted test token passes (`exit 0`), and run `actionlint`, `zizmor`, `test_runner_tools`, `test_workflow_contracts`, and `devops ci --check`.
