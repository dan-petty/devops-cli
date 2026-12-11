# Design: #6428

## Architecture

Documentation-only update to `k8s/README.md` directly after the seven-day `devops-cli-config-changes` query (`#5221`):

1. Add the `kubectl get --raw` + `jq` query listing non-dry-run writes to `devops-cli-config`, `devops-cli-config-overrides`, and `devops-cli-config-sandbox` (using `IN(...)` rather than `startswith(...)` so `devops-cli-config-changes` is excluded) over the last 7 days with timestamp, username, verb, and `fieldManager`.
2. Add the `jq -s` count query verifying zero audit events carry `requestObject` or `responseObject`.
3. Explain each `fieldManager` value (`kubectl-edit`, `kubectl-patch`, `argocd-controller`, `kubectl-client-side-apply`).
4. Replace the stale sentence claiming no record remains after direct `kubectl` edits.
