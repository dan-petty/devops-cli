# Proposal: #9827

## Why

`devops k8s push-secrets` reads each live Secret with `kubectl get secret/NAME -n NAMESPACE --ignore-not-found -o json`. Since Kubernetes 1.21, kubectl leaves `metadata.managedFields` out of that output without `--show-managed-fields`. So `LiveSecret.owned_keys` and `LiveSecret.foreign_keys` are always empty on a real cluster.

`SecretPlan.changed` counts a key that the field manager `devops-cli` owns and the push no longer writes as removed. With empty owners, it never counts one. Server-side apply still removes the key, but the push restarts no workload. A running pod then keeps the old value until some other restart. Such a key is, for example, the key of a row that a change removed, as `DEVOPS_CLI_AI_API_KEY` of `devops/devops-cli` (#9836).

## What Changes

- `_secret_args` adds `--show-managed-fields`. `argo/helm_records.py` already reads Secrets with it.
- `FakeCluster` leaves `managedFields` out unless the argv has the flag, as kubectl does.
- The dry run lists the read with the flag.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `cluster-secret-keys`: the push reads the owners of the keys of a live Secret.

## Impact

- `src/devops_cli/k8s/secret_push.py`, `tests/support/cluster_secret_fakes.py` and the dry-run tests.
- A push now restarts the workloads of a Secret when it removes a key that it owns alone. Before, server-side apply removed the key with no restart.
- The change fits one pull request, together with #9778, which changes the same file. It deletes no code.

## Feasibility

Read on 2026-12-14 with kubectl v1.37.4 on the homelab cluster:

- `kubectl get secret/mcp-server -n devops -o json | jq '.metadata | has("managedFields")'` gives `false`.
- The same command with `--show-managed-fields` gives one entry: manager `devops-cli`, operation `Apply`, keys `DEVOPS_CLI_ARGOCD_TOKEN` and `DEVOPS_CLI_MCP_TOKEN`. No value was read.
- Two reviews of this change ran the push code on that object. Without the flag, `changed()` gave False and the plan showed `would restart: none`. With the flag, it gave True.

## Existing Tool Considered

kubectl has the flag `--show-managed-fields`, and the change uses it. Cost: about 15k tokens and 20 minutes.
