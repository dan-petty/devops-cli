# Proposal: #9778

## Why

`devops k8s push-secrets` adopts the live value of a keyring entry that is empty and stores it in the keyring (`_plan_entry` in `src/devops_cli/k8s/secret_push.py`). For the keys `DEVOPS_CLI_ARGOCD_TOKEN` and `DEVOPS_CLI_GRAFANA_TOKEN` of Secret `devops/mcp-server`, that is wrong. A push from a devops-cli older than #9750 writes `argocd.token` (an admin session) and `grafana.token` (the Admin service account `devops-cli`) to those keys. A later push then adopts the admin value into `argocd_mcp_token` or `grafana_mcp_token`, and each client of `/planning/mcp`, such as Open WebUI, acts with it.

Reviews G and H of PR #9764 also found defects in the Argo CD token commands of k8s/README.md (Cluster Secrets): the check uses the current context, a token ID that looks like a flag stops the delete step, the stop line gives the same advice for each cause, `set -o pipefail` stays on in the shell, and the plan line is not printed when `--plan` exits 1.

## What Changes

- `SecretEntry` gets the field `adopt` (default true). With `adopt` false, the push never takes a live value into the keyring, the dry run lists no keyring write for the key unless a generator makes its value, and the skip warning says that the push does not adopt the live value.
- The two token keys of `devops/mcp-server` set `adopt=False`. A key with an empty keyring entry is left out of the apply, so server-side apply removes a value that an earlier push wrote, and the push restarts `deployment/mcp-server`.
- k8s/README.md (Cluster Secrets): the table rows and the bullets of the two keys tell the new behavior. The token commands run in a subshell, print the plan line, stop on a `would adopt` of a token key (which only an older `devops` shows), name the step that stopped them, give `--context` to `devops k8s mcp-server-check`, and end the options of `argocd account delete-token` with `--`.
- The design of #9750 lists the plan guard as a decision.
- The live check of `k8s_logs` (#9740) uses a pod that exists in `kube-system`, because kubectl reads the pod object before its logs. Reviews S and T of PR #9785 found this after the merge. ARCHITECTURE.md names the namespace effect of the in-cluster keys.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `mcp-server-cluster-settings`: the token keys never adopt a live value.

## Impact

- `src/devops_cli/k8s/cluster_secrets.py`, `src/devops_cli/k8s/secret_push.py`, their tests, k8s/README.md, ARCHITECTURE.md, the k8s-logs spec and the archived changes of #9740 and #9750.
- A workstation with an empty `argocd_mcp_token` or `grafana_mcp_token` no longer copies the live token into its keyring. To keep the live token, a person or agent stores it with `devops config set`.

## Feasibility

Read on 2026-12-13:

- `_plan_entry` adopts `lives.value(adopt_ref)` for each keyring entry with no value, and `SecretEntry` has no field that turns this off.
- `SecretPlan.changed` counts a key that the field manager `devops-cli` owns and the push no longer writes as removed, so the push applies the Secret and restarts its workloads. Server-side apply then removes a field that only that manager owns.
- The real `argocd` CLI reads an argument after `--` as a token ID: `argocd --core account delete-token --account mcp-server -- -h` goes on to its client setup, and without `--` it prints its help.

## Existing Tool Considered

Kubernetes server-side apply (field ownership) removes the old token, so the change adds no removal step. The adopt switch is one field and one branch of the existing plan. Cost: about 60k tokens and 90 minutes, most of it for the stub run of the README commands.
