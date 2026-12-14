# Proposal: #9778

## Why

`devops k8s push-secrets` adopts the live value of a keyring entry that is empty and stores it in the keyring (`_plan_entry` in `src/devops_cli/k8s/secret_push.py`). For the keys `DEVOPS_CLI_ARGOCD_TOKEN` and `DEVOPS_CLI_GRAFANA_TOKEN` of Secret `devops/mcp-server`, that is wrong. A push from a devops-cli older than #9750 writes `argocd.token` (an admin session) and `grafana.token` (the Admin service account `devops-cli`) to those keys. A later push then adopts the admin value into `argocd_mcp_token` or `grafana_mcp_token`, and each client of `/planning/mcp`, such as Open WebUI, acts with it.

Reviews G and H of the pull request of #9750 also found defects in the Argo CD token commands of k8s/README.md (Cluster Secrets):

- The check uses the current context.
- A token ID that looks like a flag stops the delete step.
- The stop line gives the same advice for each cause.
- `set -o pipefail` stays on in the shell.
- The plan line is not printed when `--plan` exits 1.

## What Changes

- `SecretEntry` gets the field `adopt` (default true). With `adopt` false, the push never takes a live value into the keyring. The dry run lists no keyring write for the key, unless a generator makes its value.
- The two token keys of `devops/mcp-server` set `adopt=False`. When the keyring entry of such a key is empty and the Secret holds a value, the push applies the live value unchanged. It stores no copy, removes nothing and restarts no pod. The plan shows the new state `would keep`, and the warning names the empty keyring entry.
- The push encodes a kept value with `surrogateescape`, so a value that is not UTF-8 text goes back byte for byte.
- The dry run names the live value as the second source of such a key.
- A stop on a differing value of such a key names the replace with `--only` and `--rotate`. It tells that a delete of the keyring entry keeps the live value, instead of the advice to adopt it.
- The help of `devops k8s push-secrets` names the exception of the Argo CD and Grafana token keys.
- k8s/README.md (Cluster Secrets): the table rows and the bullets of the two keys tell the new behavior. The Rotation paragraph names the exception. The token commands:
  - run in a subshell and print the plan line;
  - stop on a `would adopt` of a token key, which only an older `devops` shows;
  - stop on a `would keep` or an `unchanged` of the Argo CD token without `rotate=--rotate`, so a run makes no token that it cannot push;
  - read the whole plan in the guard, so a long plan cannot pass on SIGPIPE;
  - name the step that stopped them, and the other tokens that stayed;
  - give `--context` to `devops k8s mcp-server-check`, and end the options of `argocd account delete-token` with `--`.
- The design of #9750 lists the plan guard as a decision.
- The live check of `k8s_logs` (#9740) uses a pod that exists in `kube-system`, because kubectl reads the pod object before its logs. Reviews S and T of the pull request of #9740 found this after the merge. ARCHITECTURE.md names the namespace effect of the in-cluster keys.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `mcp-server-cluster-settings`: the token keys never adopt a live value.

## Impact

- `src/devops_cli/k8s/cluster_secrets.py`, `src/devops_cli/k8s/secret_push.py` and their tests.
- The help of `devops k8s push-secrets` and the generated command reference.
- k8s/README.md, ARCHITECTURE.md, the k8s-logs spec, and the archived changes of #9740 and #9750.
- A workstation with an empty `argocd_mcp_token` or `grafana_mcp_token` no longer copies the live token into its keyring.
- A push from such a workstation keeps the live tokens and restarts no pod. This includes the push of `deploy-stack`.
- An old admin token that an earlier push wrote stays live until the token commands of k8s/README.md replace it with `rotate=--rotate`. On the homelab cluster on 2026-12-14, the plan showed `unchanged` for `DEVOPS_CLI_ARGOCD_TOKEN` and `would skip` for `DEVOPS_CLI_GRAFANA_TOKEN`. So no admin token is live there.
- The change fits one pull request, together with #9827, which changes the same file.

## Feasibility

Read on 2026-12-13:

- `_plan_entry` adopts `lives.value(adopt_ref)` for each keyring entry with no value, and `SecretEntry` has no field that turns this off.
- `SecretPlan.changed` counts a key as removed when the field manager `devops-cli` owns it and the push no longer writes it. Then the push applies the Secret and restarts its workloads. Server-side apply then removes a field that only that manager owns. So a token key left out of the apply loses a value that an earlier push wrote, even a token that works. Two reviews of this change found 3 more paths to such a removal. The owner chose on 2026-12-14 to keep the live value instead.
- The real `argocd` CLI reads an argument after `--` as a token ID: `argocd --core account delete-token --account mcp-server -- -h` goes on to its client setup, and without `--` it prints its help.

## Existing Tool Considered

Kubernetes server-side apply leaves a field unchanged when the apply holds its live value, so the kept state needs no extra write step. The adopt switch is one field and one branch of the existing plan. Cost: about 120k tokens and 3 hours, most of it for the stub runs of the README commands.
