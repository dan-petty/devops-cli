## 1. Implementation

- [x] 1.1 Add `render_gitleaks_domain_config` and `sync_gitleaks_domain_config` in `src/devops_cli/security/gitleaks.py`.
- [x] 1.2 Call `sync_gitleaks_domain_config` during `_run_post_start_lifecycle` in `src/devops_cli/commands/devcontainer.py`.

## 2. Verification

- [x] 2.1 Add tests in `tests/commands/test_devcontainer_gitleaks_domain.py` covering configured domain detection and unconfigured setup notice.
- [x] 2.2 Run `pytest`, `mypy`, `ruff`, `bandit`, `devops docs check`, and `devops test fail-to-pass --base origin/main`.
