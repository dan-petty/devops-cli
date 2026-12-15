# Tasks

## 1. Behavior

- [x] 1.1 Add failing invariant test in `tests/invariants/test_devcontainer_config.py` checking wheel `force-include` files in `.dockerignore`, `Dockerfile`, and `.devcontainer/Dockerfile`
  - Verification: `$ uv run pytest -n 0 -q tests/invariants/test_devcontainer_config.py`
- [x] 1.2 Copy `.gitleaks.toml` into `/tmp/devops-cli/` in `.devcontainer/Dockerfile`
  - Verification: `$ uv run pytest -n 0 -q tests/invariants/test_devcontainer_config.py`
