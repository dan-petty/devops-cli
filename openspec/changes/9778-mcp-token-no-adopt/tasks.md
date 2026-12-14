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
