# Design

## Decisions

- **A credential of its own.** `argocd.mcp_token` holds the token of the account `mcp-server`. The table of Secret `devops/mcp-server` reads it, and `argocd.token` stays the token of the workstation.
- **The token comes from the Argo CD CLI.** `argocd --core account generate-token --account mcp-server` signs the token in the process with the server key, through the kube credentials of the operator. It needs no admin password. The output goes through a pipe into `devops config set --from-file -`, so no agent sees it.
- **A Grafana credential of its own, empty by default.** `grafana.mcp_token` holds a token of a service account with role Viewer. No command makes that token: the anonymous user of Grafana already reads the dashboards, so the key stays optional. `grafana.token` stays the token of the workstation, which devops-cli mints for the Admin service account `devops-cli`.
- **Token IDs and deletion.** Each token gets an ID with the time it was made. The token does not expire, and an account can make and delete its own tokens even when its role does not allow `update` on accounts (argo-cd v3.6.6 `server/account/account.go`). So the README commands delete each other token of the account after the check passes, which also removes tokens that a holder of an exposed token made.
- **A context overlay with no credential.** `argocd --core` reads the namespace of the kube context, and the context of a workstation may name another namespace. A temporary kubeconfig file adds a context with namespace `argocd` that names the cluster and user of the context of setting `k8s.context`, which the push also uses, and `KUBECONFIG` merges it. The user kubeconfig is not changed.
- **The commands stop on a plan that is not clean.** The plan runs with the same `--rotate` as the push. It stops on `differs`, `invalid`, a `would adopt` of a token key, or a `would rotate` of a key other than `DEVOPS_CLI_ARGOCD_TOKEN`. So a run again after a stop replaces only the Argo CD token. The last command fails when a token other than the new one is left.

## Rejected alternatives

- **Keep `argocd.token`.** It is the admin session of the person who pushes: each client of `/planning/mcp` could act with it.
- **Mint the token in `push-secrets`.** The push resolves each value with no request, and its dry run lists requests only. A mint is a request with an admin credential in the middle of that step.
- **`argocd login` and a port-forward.** The CLI then keeps the admin session in its config file, and the operator types the admin password.
