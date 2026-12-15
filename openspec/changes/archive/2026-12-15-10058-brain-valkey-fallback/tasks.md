# Tasks

- [x] Add failing tests in `tests/valkey/test_tiered.py` covering unconfigured/disabled tier (`source`), failed tier build (`fallback`), and `require_agent_no_github_credentials()` disabling `shared_cache_tier()`.
- [x] Update `tests/commands/k8s/test_k8s_devops_stack.py` to expect `("devops-cli", "VALKEY_SWEEP_PASSWORD")` in `workflowtemplate-roadmap-split.yaml`.
- [x] Implement `_ProcessTier.is_failed()` / `shared_cache_tier_failed()` in `src/devops_cli/valkey/cache.py` and update `TieredMapping.__getitem__` in `src/devops_cli/valkey/tiered.py`.
- [x] Disable the shared cache tier inside `require_agent_no_github_credentials()` in `src/devops_cli/roadmap/phases/guard.py`.
- [x] Mount `DEVOPS_CLI_VALKEY_PASSWORD` (`VALKEY_SWEEP_PASSWORD`) in `k8s/devops/workflowtemplate-roadmap-split.yaml`.
- [x] Verify tests, `argo lint`, `kubeconform`, and `devops docs check` pass.
