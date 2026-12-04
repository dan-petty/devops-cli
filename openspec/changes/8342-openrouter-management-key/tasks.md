# Tasks

## 1. Management key

Kind: new-behavior.

- [x] 1.1 The command reads `openrouter.management_key`, ignores `openrouter.api_key`, and names the management key in its error (#8342)
  - Verification: `$ uv run devops ci test tests/ai/spend/test_openrouter_reconcile.py -n 4`
- [x] 1.2 Secret row `devops/openrouter-activity` holds `DEVOPS_CLI_OPENROUTER_MANAGEMENT_KEY` with no `adopt_from`, and the CronJob reads it
  - Verification: `$ uv run devops ci test tests/k8s tests/security/test_config_declarations.py tests/commands/k8s/test_k8s.py -n 4`

## 2. Checks

Kind: other.

- [x] 2.1 Verify the static checks pass
  - Verification: `$ uv run devops ci --check --only lint,format,docs,constructs,openspec`
