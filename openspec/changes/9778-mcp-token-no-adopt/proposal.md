# Proposal: #9778

## Why

`devops k8s push-secrets` adopts the live value of a keyring entry that is empty and stores it in the keyring (`_plan_entry` in `src/devops_cli/k8s/secret_push.py`). For the keys `DEVOPS_CLI_ARGOCD_TOKEN` and `DEVOPS_CLI_GRAFANA_TOKEN` of Secret `devops/mcp-server`, that is wrong. A push from a devops-cli older than #9750 writes `argocd.token` (an admin session) and `grafana.token` (the Admin service account `devops-cli`) to those keys. A later push then adopts the admin value into `argocd_mcp_token` or `grafana_mcp_token`, and each client of `/planning/mcp`, such as Open WebUI, acts with it.

Reviews G and H of PR #9764 also found defects in the Argo CD token commands of k8s/README.md (Cluster Secrets):

- The check uses the current context.
- A token ID that looks like a flag stops the delete step.
- The stop line gives the same advice for each cause.
- `set -o pipefail` stays on in the shell.
- The plan line is not printed when `--plan` exits 1.

## What Changes

- `SecretEntry` gets the field `adopt` (default true). With `adopt` false, the push never takes a live value into the keyring. The dry run lists no keyring write for the key, unless a generator makes its value.
- The two token keys of `devops/mcp-server` set `adopt=False`. A key with an empty keyring entry is left out of the apply. So server-side apply removes a value that an earlier push wrote, and the push restarts `deployment/mcp-server`.
- The plan shows `would remove` for an optional key that the push leaves out, when `devops-cli` owns its live value alone. The warning of such a token key says so. This depends on #9827: the push reads the owners of the keys.
- A stop on a differing value of such a key names the replace with `--only` and `--rotate`. It does not advise a delete of the keyring entry, because the next push then removes the live value.
- The help of `devops k8s push-secrets` names the exception of the Argo CD and Grafana token keys.
- k8s/README.md (Cluster Secrets): the table rows and the bullets of the two keys tell the new behavior. The Rotation paragraph names the exception. The token commands:
  - run in a subshell and print the plan line;
  - stop on a `would adopt` of a token key, which only an older `devops` shows;
  - stop on a `would remove` of the Grafana token, and on a `would remove` of the Argo CD token without `rotate=--rotate`;
  - read the whole plan in the guard, so a long plan cannot pass on SIGPIPE;
  - name the step that stopped them, and the other tokens that stayed;
  - give `--context` to `devops k8s mcp-server-check`, and end the options of `argocd account delete-token` with `--`.
- The design of #9750 lists the plan guard as a decision.
- The live check of `k8s_logs` (#9740) uses a pod that exists in `kube-system`, because kubectl reads the pod object before its logs. Reviews S and T of PR #9785 found this after the merge. ARCHITECTURE.md names the namespace effect of the in-cluster keys.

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
- Each push of `devops/mcp-server` from such a workstation removes the live token that an earlier push wrote, and restarts `deployment/mcp-server`. This includes the push of `deploy-stack`, and a token that works. The Argo CD tools then get HTTP 401 until an agent runs the token commands of k8s/README.md again. So push that Secret from the workstation whose keyring holds the token.

## Feasibility

Read on 2026-12-13:

- `_plan_entry` adopts `lives.value(adopt_ref)` for each keyring entry with no value, and `SecretEntry` has no field that turns this off.
- `SecretPlan.changed` counts a key that the field manager `devops-cli` owns and the push no longer writes as removed, so the push applies the Secret and restarts its workloads. Server-side apply then removes a field that only that manager owns.
- The real `argocd` CLI reads an argument after `--` as a token ID: `argocd --core account delete-token --account mcp-server -- -h` goes on to its client setup, and without `--` it prints its help.

## Existing Tool Considered

Kubernetes server-side apply (field ownership) removes the old token, so the change adds no removal step. The adopt switch is one field and one branch of the existing plan. Cost: about 120k tokens and 3 hours, most of it for the stub runs of the README commands.
