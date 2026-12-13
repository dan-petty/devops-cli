# Tasks

## 1. Behavior

- [x] 1.1 Write the failing tests: the table of Secret `devops/mcp-server` reads `argocd_mcp_token` for `DEVOPS_CLI_ARGOCD_TOKEN` and `grafana_mcp_token` for `DEVOPS_CLI_GRAFANA_TOKEN`, the declarations and `devops config audit-keys` list both credentials, and the error of a refused Argo CD token with no admin password names `argocd.mcp_token`.
  - Verification: `$ uv run pytest -q tests/commands/k8s/test_k8s_mcp_server_check.py tests/security/test_config_declarations.py tests/commands/test_config_audit_keys.py tests/argo/test_argo_credentials.py`
- [x] 1.2 Add the credentials `argocd.mcp_token` and `grafana.mcp_token`, read them in the table, and name `argocd.mcp_token` in the error.
  - Verification: `$ uv run pytest -q tests/commands/k8s/test_k8s_mcp_server_check.py tests/security/test_config_declarations.py tests/commands/test_config_audit_keys.py tests/argo/test_argo_credentials.py tests/k8s/test_cluster_secret_push.py tests/k8s/test_cluster_secret_plan.py`

## 2. Documents

- [x] 2.1 Give the commands of the Argo CD token in `k8s/README.md` (Cluster Secrets), the rows of the two optional keys and the rule for the Grafana token, and name both tokens, the role of each and each WorkflowTemplate that loads Secret `devops-cli` in SECURITY.md.
  - Verification: `$ uv run devops docs check`
- [x] 2.2 Run the overlay of the README commands with `argocd --core --kube-context argocd-core account list` and `account get --account mcp-server -o json` in place of `generate-token`. Limit: it lists the accounts, the JSON of the account has key `tokens` or no tokens, and the overlay file holds 0 credential fields.

## Workflow follow-up

- Pending an agent: after the merge, and after Argo CD synced dan-petty/homelab PR #1433 (merge commit `42101837`), run the commands of `k8s/README.md` (Cluster Secrets) for `DEVOPS_CLI_ARGOCD_TOKEN`. Then send one list request with the token, which prints only `true` or `false`: `printf 'Authorization: Bearer %s\n' "$(uv run keyring get devops-cli argocd_mcp_token)" | curl -s -H @- "$(uv run devops config get argocd.url)/api/v1/applications" | jq '[.items[]?.metadata.name] | index("argocd") != null'`. Then send one sync request with the token and print only the status: `printf 'Authorization: Bearer %s\n' "$(uv run keyring get devops-cli argocd_mcp_token)" | curl -s -o /dev/null -w '%{http_code}\n' -X POST -H @- -H 'Content-Type: application/json' -d '{"dryRun":true}' "$(uv run devops config get argocd.url)/api/v1/applications/devops/sync"`. A second agent posts the result on #9750 in one comment. Limit: the plan shows no key `would adopt`, `differs` or `invalid`; the commands print that the new token is the only token of the account; `devops k8s mcp-server-check` exits 0; the list request prints `true`; the sync request prints `403`; and the commands print 0 characters of the token.
- Pending a person: review the diff in tuicr (tuicr -r <base>..HEAD).
