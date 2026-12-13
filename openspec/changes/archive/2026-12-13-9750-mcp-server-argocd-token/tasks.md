# Tasks

## 1. Credential

- [x] 1.1 Write the failing tests: the table of Secret `devops/mcp-server` reads `argocd_mcp_token` for `DEVOPS_CLI_ARGOCD_TOKEN`, and the declarations list the credential and its variable.
  - Verification: `$ uv run pytest -q tests/commands/k8s/test_k8s_mcp_server_check.py tests/security/test_config_declarations.py`
- [x] 1.2 Add the credential `argocd.mcp_token` and read it in the table.
  - Verification: `$ uv run pytest -q tests/commands/k8s/test_k8s_mcp_server_check.py tests/security/test_config_declarations.py tests/k8s/test_cluster_secret_plan.py`

## 2. Documents

- [x] 2.1 Give the commands of the token in `k8s/README.md` (Cluster Secrets), and name the token, its role and each WorkflowTemplate that loads Secret `devops-cli` in SECURITY.md.
  - Verification: `$ devops docs check`
- [x] 2.2 Run the overlay of the README commands with `argocd --core --kube-context argocd-core account list` in place of `generate-token`. Limit: it lists the accounts, and the overlay file holds 0 credential fields.

## Workflow follow-up

- Pending an agent: after the merge and the sync of dan-petty/homelab#1431, run the commands of `k8s/README.md` (Cluster Secrets) for `DEVOPS_CLI_ARGOCD_TOKEN`, then `devops k8s mcp-server-check`. A second agent posts the result on #9750 in one comment. Limit: the check exits 0, and the commands print 0 characters of the token.
- Pending a person: review the diff in tuicr (tuicr -r <base>..HEAD).
