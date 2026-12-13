# Proposal: #9750

## Why

The MCP server tool `argo_cd_applications_list` gets HTTP 401 from Argo CD, so Open WebUI and the roadmap jobs get no Argo CD data. `devops k8s push-secrets` fills `DEVOPS_CLI_ARGOCD_TOKEN` of Secret `devops/mcp-server` from keyring `argocd_token` (`argocd.token`), which is the admin session of the person who runs the push. Each client of `/planning/mcp`, Open WebUI too, would act with that session. The Secret holds no Argo CD token today, so the tool gets 401.

## What Changes

- A new credential `argocd.mcp_token` (keyring `argocd_mcp_token`): the token of the Argo CD account `mcp-server`, which dan-petty/homelab#1431 declares with API tokens only and a role that allows only `get` on applications.
- Secret `devops/mcp-server` takes `DEVOPS_CLI_ARGOCD_TOKEN` from `argocd.mcp_token`, never from `argocd.token`.
- `k8s/README.md` (Cluster Secrets) gives the commands that make the token with `argocd account generate-token`, store it with `devops config set --from-file -` and push it, and print 0 characters of it.
- SECURITY.md (MCP Server on the Network) names the token and its role, and each WorkflowTemplate that loads Secret `devops-cli` (a finding of the review of #9736).

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `mcp-server-cluster-settings`: the Argo CD token of the server comes from `argocd.mcp_token`.

## Impact

- `src/devops_cli/config/env.py` and `src/devops_cli/k8s/cluster_secrets.py`, and their tests.
- After the merge, an agent makes the token and runs `devops k8s push-secrets --only devops/mcp-server`, which restarts Deployment `mcp-server`. A push from an older checkout no longer writes the key, because its table reads `argocd.token`, which the keyring does not hold.
- `argocd.token` keeps its use on the workstation (`devops argo`).

## Feasibility

Read on 2026-12-13:

- `kubectl -n devops get secret mcp-server -o json | jq -r '.data | keys[]'` prints only `DEVOPS_CLI_MCP_TOKEN`.
- `devops k8s mcp-server-check` (v0.342.0): `argo_cd_applications_list` fails with `Argo CD refused the stored token (argocd.token) with HTTP 401`.
- `argocd --core --kube-context argocd-core account list`, with the overlay context of the README commands, prints the accounts of Argo CD. The overlay file holds 0 credential fields.
- `devops config set <credential> --from-file -` reads stdin with no line added or removed (`src/devops_cli/commands/config.py:243`), so the commands remove the newline of the argocd output with `tr -d '\n'`.

## Existing Tool Considered

Argo CD local accounts and `argocd account generate-token` make the token ([user management](https://argo-cd.readthedocs.io/en/stable/operator-manual/user-management/)), `devops config set --from-file -` stores it, and `devops k8s push-secrets` writes it. The change adds one credential row and changes one source, and builds no mint code. A mint step in `push-secrets` was rejected: the push resolves its values with no request, so a dry run makes none.
