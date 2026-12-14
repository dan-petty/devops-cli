## 1. Tests

- [x] 1.1 Extend `test_a_live_key_that_no_row_writes_restarts_the_workloads` to assert removed-key names in `--plan` and push output with no value leaked.
- [x] 1.2 Add `test_a_foreign_live_key_with_no_row_is_not_listed_as_removed`.

## 2. Implementation

- [x] 2.1 Add `SecretPlan.removed_keys()` and render removed keys in `secret_line()` in `src/devops_cli/k8s/secret_push.py`.

## 3. Live Verification

- [x] 3.1 Push live `devops/devops-cli` to drop `DEVOPS_CLI_AI_API_KEY`, verify key names only, run `workflowtemplate/roadmap-funnel`, and run second-agent verification.
