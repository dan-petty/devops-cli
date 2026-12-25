# Tasks

## 1. Root of the commands

Kind: behavior.

- [x] 1.1 Add `tests/commands/test_checkout_root.py`, which runs each command in a workspace folder, in a clone under `repos/` and in a linked worktree of the clone. The cases of the clone and of the worktree fail on the base.
  - Verification: `$ uv run pytest -n 4 -q tests/commands/test_checkout_root.py`
- [x] 1.2 Use `find_repo_root` in the five modules, and give `manifest_location` the target of the scan in the Kube-linter, Pluto and Kubeconform adapters.
  - Verification: `$ uv run pytest -n 4 -q tests/commands/test_checkout_root.py tests/commands/test_uv.py tests/commands/test_new.py tests/commands/test_test_runner.py tests/core/test_scan_complexity.py tests/security/test_security_kubelinter.py tests/security/test_security_kubeconform.py tests/security/test_secops.py tests/commands/test_repos.py`
