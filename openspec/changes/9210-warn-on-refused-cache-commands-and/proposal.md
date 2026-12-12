# Proposal

## Why

For about 4 days the cache Valkey refused each rag and brain command of the roadmap Service with NOPERM, and no log line at the default level showed the cause. #9210 records 276,000 refused commands and a tier hit count of 0, because `ValkeyCacheTier._send` logs each failed command at debug only and a reply error opens no breaker. The same issue records a second gap: `push-secrets` runs `kubectl rollout restart` and does not wait for the rollout, so a push reports success while the new pod does not start. A person or an agent must then check the pod by hand.

## What Changes

- `ValkeyCacheTier._send` logs the first failed command of each `op` and error label in a process at WARNING. The message names the op, the error label and the reply text. Later failures of the same `op` and error label stay at debug. The breaker and `devops_cli_valkey_cache_errors_total` do not change.
- `_restart` in `src/devops_cli/k8s/secret_push.py` runs `kubectl rollout status` for each restarted workload after `kubectl rollout restart`. The command passes `--timeout` from the new constant `DEFAULT_K8S_ROLLOUT_TIMEOUT_SECONDS` (180) in `src/devops_cli/config/defaults.py`. A non-zero exit raises `ClusterSecretWriteError` and names the workload and the steps already done. `--plan` and `--no-restart` run no `rollout status`.
- `--dry-run` lists `kubectl rollout status` after each `kubectl rollout restart`, under the same conditions, so it still lists each request that a push makes.
- `devops k8s bootstrap-roadmap-key` pushes through the same code, so a key replacement waits for the rollout of `deployment/roadmap-service` before it deletes the old key. The sentence at `k8s/README.md:376`, the comment in `roadmap_key_bootstrap.py` and the help text of `--force` change to match.
- The Cluster Secrets section of `k8s/README.md` states that a push waits for each restarted workload.
- The change adds no command, option or setting. The warning log line and the failed push are observable behavior, so the change carries spec deltas.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `valkey-cache-tier`: the tier warns once for each refused command op and error label, and keeps later refusals at debug, with no change to the breaker or the error counter.
- `cluster-secret-keys`: a push waits for each restarted workload with `kubectl rollout status` under a timeout, fails on a non-zero exit, `deploy-stack` pushes with no wait, `--dry-run` lists the wait, and the Cluster Secrets section of `k8s/README.md` states the wait.
- `roadmap-service-deployment`: a key replacement deletes the old key only after the rollout of the Service passes, and a failed rollout stops the run before the delete.

## Impact

- `src/devops_cli/valkey/cache.py`: the `_send` failure log and a per-tier set of the logged `(op, error)` pairs.
- `src/devops_cli/k8s/secret_push.py`: `PushOptions.wait`, `_restart` and its rollout-status call, and `_plan_writes`, which lists the wait for `--dry-run`.
- `src/devops_cli/commands/k8s/cluster_secret_push.py`: `push_for_stacks` sets `wait=False`, so `devops k8s deploy-stack` keeps its push with no wait.
- `src/devops_cli/lang/en/help.py`: the `deploy_stack` help text says that its push does not wait. `docs/commands/k8s.md` follows from `devops docs generate`.
- `src/devops_cli/commands/k8s/roadmap_key_bootstrap.py`: the comment at the delete step and the help text of `--force`. `docs/commands/k8s.md` follows from `devops docs generate`.
- `src/devops_cli/config/defaults.py`: `DEFAULT_K8S_ROLLOUT_TIMEOUT_SECONDS`.
- `k8s/README.md`: the Cluster Secrets section and the `bootstrap-roadmap-key` bullet.
- `tests/valkey/test_valkey_cache_tier.py`, `tests/k8s/test_cluster_secret_push.py`, `tests/k8s/test_cluster_secret_plan.py` and `tests/commands/k8s/test_bootstrap_roadmap_key.py`: the new tests, and the rollout assertions that the added `rollout status` call changes.
- `tests/support/cluster_secret_fakes.py`: the fake cluster answers `kubectl rollout status` and can fail it.
- No dependency, API or manifest changes. The change deletes no code.

The change fits one pull request.

## Feasibility

- The logging gap is confirmed in the source: `src/devops_cli/valkey/cache.py:228` logs a failed command at debug only, and `src/devops_cli/valkey/cache.py:109` sets `exclude=[ValkeyCommandError]`, so a reply error opens no breaker.
- The restart gap is confirmed in the source: `_restart` at `src/devops_cli/k8s/secret_push.py:628` runs `kubectl rollout restart` at `src/devops_cli/k8s/secret_push.py:640` and runs no `kubectl rollout status`.
- `kubectl rollout status` is the standard wait of the installed tool: the agent step record of 2026-12-09 in #9210 runs `kubectl rollout status deploy/valkey-devops -n llm --timeout=180s` and reports `rolled out`. The issue states that `valkey-server` stops at start with a bad aclfile and that a new pod mounts the current Secret, so a ready pod has loaded the pushed aclfile.
- The premise holds, so the change plans the two fixes as written.

## Existing Tool Considered

`kubectl` (https://github.com/kubernetes/kubectl, Apache-2.0) covers the wait through `kubectl rollout status`, which exits non-zero when the rollout does not complete and takes `--timeout`. The repository already uses it. The alternatives check of 2026-12-12 in #9210 gives `in-use` and finds no external tool for a once-only warning log on a refused command. For that log the tier keeps a set of the logged `(op, error)` pairs, which is about 10 lines with no new dependency. The change deletes no internal code.
