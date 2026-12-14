# Tasks

## 1. Behavior

- [x] 1.1 Write the tests. A push of `devops/mcp-server` with empty keyring entries for the two tokens and live values that the push wrote stores nothing, applies only `DEVOPS_CLI_MCP_TOKEN`, restarts the pod and names the empty entry. The dry run lists only the keyring write of `mcp_token`.
  - Verification: `$ uv run pytest -q tests/k8s/test_cluster_secret_push.py tests/k8s/test_cluster_secret_plan.py -k "never_adopt_a_live or never_adopts"`
- [x] 1.2 Add `SecretEntry.adopt`, set it to false on the two token keys, and follow it in the plan, the skip warning and the dry run.
  - Verification: `$ uv run pytest -q -n 4 tests/k8s tests/commands/k8s tests/security`

## 2. Documents

- [x] 2.1 Tell the behavior in k8s/README.md (Cluster Secrets), and fix the token commands: a subshell, the plan line, the guard, the stop line of each step, `--context` and `--` for the delete.
  - Verification: `$ uv run devops docs check`
- [x] 2.2 List the plan guard of #9750 as a decision, and correct the live check of #9740 and its documents.
  - Verification: `$ openspec validate --all --strict`

## 3. Review fixes of PR #9812

- [x] 3.1 Write the tests: the skip warning of a token key for each live state, and the stop of a differing token key. Then make the warning and the stop tell what the push does, and remove the branch of `_plan_reads` that no row can reach.
  - Verification: `$ uv run pytest -q tests/k8s/test_cluster_secret_push.py tests/k8s/test_cluster_secret_plan.py -k "never_adopt or skip_warning_of_a_token or differing_token_key"`
- [x] 3.2 Name the exception in the help of `devops k8s push-secrets` and in the Rotation paragraph. Fix the advice after a plan stop, the guard pipe and the list of tokens that stayed in the README commands, and split the long sentences.
  - Verification: `$ uv run devops docs check`
