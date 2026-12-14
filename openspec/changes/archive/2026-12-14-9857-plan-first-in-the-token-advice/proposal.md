# Proposal: #9857

## Why

The fix of #9778 and #9827 merged with open findings of its last reviews:

- The guard of the token commands in k8s/README.md (Cluster Secrets) gives the plan to `grep` through a pipe. ugrep stops at the first match, so `printf` can end with SIGPIPE. With `pipefail`, the guard then reads no match, and a plan with `differs` can pass. In the Bash tool of Claude Code, `grep` runs ugrep.
- The stop for a differing token key of `devops/mcp-server` advises `devops k8s push-secrets --only devops/mcp-server --rotate`. That command also replaces a differing `DEVOPS_CLI_MCP_TOKEN` and restarts the pod. The advice has no `--context`, so a copy runs on the default context.
- The Grafana advice has no next step when `DEVOPS_CLI_ARGOCD_TOKEN` also shows `would rotate`.
- The plan stop line tells a person to rotate an `unchanged` token. A failed account read gives a misleading cleanup text.
- No test has a live key that `devops-cli` and another manager both own. A removal of `- self.live.foreign_keys` from `SecretPlan.removed_keys` passes all tests.
- Some archive sentences have more than 25 words, and the archive of #9740 names a pull request number.

## What Changes

- The guard reads the plan as a here-string (`<<<"$plan"`), with no pipe. It goes on only when grep finds no match (status 1), so a grep error stops it. The block runs in bash or zsh.
- The stop advice of a key that never adopts names `devops k8s push-secrets --only <secret> --context <context> --rotate --plan` first. It tells that a replace can also rotate other keys of these Secrets. It names each Secret one time.
- The Grafana bullet tells how to delete an old Argo CD token from the keyring, and to run the token commands with `rotate=--rotate` after the push.
- The plan stop line tells that an `unchanged` Argo CD token needs no change. The cleanup text says when the account read failed, and when no other token stayed.
- A new test: a key that `devops-cli` and another manager both own is not removed, and no workload restarts.
- The archives of #9740 and #9750 get shorter sentences, and the archive of #9740 names no pull request number.

## Capabilities

- Modified: `mcp-server-cluster-settings` (the stop advice of a token key).
- Modified: `cluster-secret-keys` (a key that another manager also owns).

## Impact

- `src/devops_cli/k8s/secret_push.py`: `PushPlan` holds the context of the push, and `_no_adopt_hint` uses it.
- `tests/k8s/test_cluster_secret_push.py`, `k8s/README.md`, 2 archives and 2 specs.
- This change fits one pull request. It shares the pull request of #9941, because both change k8s/README.md.

## Feasibility

- The advice test fails on main and passes with the change.
- With `- self.live.foreign_keys` removed, the new test fails, and the test of a key that only External Secrets owns still passes.
- A harness ran the token commands with stubs of `devops`, `argocd` and `kubectl`: 14 cases in bash and in zsh. All 28 cases pass.
- A second harness ran 55 cases in bash, in zsh and in zsh with a `grep` function that runs ugrep. 54 of 55 cases pass in each shell. The 1 other case expects the old cleanup text. With a `grep` that returns status 2, the commands stop at the plan and make no token.

## Existing Tool Considered

- Bash here-strings and `grep -E` cover the guard. No new tool is necessary.
