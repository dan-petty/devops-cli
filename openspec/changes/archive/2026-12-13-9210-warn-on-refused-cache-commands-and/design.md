# Design

## Context

See `proposal.md` for the motivation. The tier logs a failed command at `src/devops_cli/valkey/cache.py:228` and excludes `ValkeyCommandError` from the breaker at `src/devops_cli/valkey/cache.py:109`. `_restart` at `src/devops_cli/k8s/secret_push.py:628` runs `kubectl rollout restart` at `src/devops_cli/k8s/secret_push.py:640` and runs no wait. `execute_push` already wraps a mid-write failure in `ClusterSecretWriteError` with the steps in `completed` (`src/devops_cli/k8s/secret_push.py:687`), and the command prints them (`src/devops_cli/commands/k8s/cluster_secret_push.py:122`).

## Goals / Non-Goals

**Goals:**

- One default-level log line for the first refusal of each op and error label in a process, with the reply text.
- A push that fails when a restarted workload does not finish its rollout, with the workload and the steps already done in the failure.
- One timeout constant for the wait in `src/devops_cli/config/defaults.py`.

**Non-Goals:**

- No change to the breaker, the error counter, the cache key layout or the cache tiers.
- No retry of a failed rollout, no probe of the aclfile and no second Valkey user.
- No user setting for the rollout timeout.
- No change to `--plan` output, to the requests of `--no-restart` or to the requests of `deploy-stack`. The `--dry-run` list gains the wait (decision 6).

## Decisions

### 1. A per-tier set of the logged `(op, error)` pairs gates the WARNING

`ValkeyCacheTier.__init__` gets `self._logged_failures: set[tuple[str, str]] = set()`. In `_send`, the failure path computes `error = _error_of(exc)` once. When `(op, error.value)` is not in the set, it adds the pair and logs the failure at WARNING with the op, the error label and `exc`. When the pair is in the set, it logs the same failure at debug, as `src/devops_cli/valkey/cache.py:228` does now. `_count_error(op, error)` runs for each failure, as it does now.

The set lives on the tier, which is one per process for the shared cache and one per roadmap-state tier, so the warning appears once for each tier and pair. The message gives the op and the label as fields and the reply text last, so a test can assert `get`, `reply` and `NOPERM`.

### 2. The breaker and the counter do not change

The breaker keeps `exclude=[ValkeyCommandError]` (`src/devops_cli/valkey/cache.py:109`), so a reply error still opens no breaker, and `_count_error` still adds one to `devops_cli_valkey_cache_errors_total` for each refused command. The change adds logging only.

### 3. `_restart` waits for each workload it restarts

`_restart` calls `_kubectl` with `["rollout", "status", workload, "-n", namespace, f"--timeout={DEFAULT_K8S_ROLLOUT_TIMEOUT_SECONDS}s"]` after it appends the workload to `plan.restarted`. The wait runs only under `if not preview:` and only when `options.wait` is set (decision 8), after the restart call. The `finally` in `_write` then records the restarted workload in `done` even when the wait fails. The `--plan` run is `preview=True`: it skips the restart call and the wait, and it still appends the workload to `plan.restarted`. The `not options.restart` branch (`--no-restart`) appends the command to `plan.restart_commands` and continues before any restart or wait.

A non-zero exit of `rollout status` raises `ClusterSecretPushError` from `_kubectl`. `_restart` adds the workload and namespace to that message, and `execute_push` wraps it in `ClusterSecretWriteError` with `completed`, so the printed failure names the workload and each step already done.

### 4. The wait uses a new 180 s constant

`DEFAULT_K8S_ROLLOUT_TIMEOUT_SECONDS: int = 180` goes in `src/devops_cli/config/defaults.py`, and the wait passes it as `--timeout=180s`. The agent step record of 2026-12-09 in #9210 shows `deploy/valkey-devops` rolled out under `--timeout=180s`, and 180 s is short enough that a stuck push fails.

### 5. The docs sentence goes in the Cluster Secrets section

The Cluster Secrets section of `k8s/README.md` gets one sentence that states that a push waits for each restarted workload with `kubectl rollout status` under the timeout.

### 6. The dry run lists the wait

`_plan_writes` in `src/devops_cli/k8s/secret_push.py` lists each request that `execute_push` makes, and the help text of `--dry-run` says that it prints the requests of a push, in order. After the change a real push runs `kubectl rollout status`, so `_plan_writes` lists `kubectl rollout status <workload> -n <namespace> --timeout=180s` after each `kubectl rollout restart`. It lists the request under the same conditions: `options.restart` is set and `<workload> exists`. A shared helper builds the status arguments, so `_restart` and `_plan_writes` cannot differ. The test `test_the_dry_run_lists_exactly_the_requests_a_push_then_makes` compares the dry-run list with the real calls, but its fake cluster has no existing workload, so the test does not see the wait. A new test gives the fake cluster a workload and compares the lists.

### 7. `bootstrap-roadmap-key` waits for the Service rollout

`devops k8s bootstrap-roadmap-key` pushes Secret `devops/roadmap-service-llm-key` through `run_push` (`src/devops_cli/commands/k8s/roadmap_key_bootstrap.py:201`), and that Secret restarts `deployment/roadmap-service`. After the change the push waits for the rollout. In a key replacement (`--force`, or no stored key), the delete of the old key therefore comes after the rollout passes, and a failed rollout stops the run before the delete. The `_step` wrapper names the step `push the Secret`. The sentence at `k8s/README.md:376` ("The command does not wait for the new pod ...") and the comment at `src/devops_cli/commands/k8s/roadmap_key_bootstrap.py:234` state the old behavior, and both change in this pull request (AGENTS.md rule 8). The archived design `openspec/changes/archive/2026-12-03-8157-roadmap-key-replace/design.md` stays as the record of its time.

### 8. `deploy-stack` pushes with no wait

`devops k8s deploy-stack` calls `push_for_stacks` (`src/devops_cli/commands/k8s/stack_lifecycle.py:1742` and `:2024`), which calls `run_push` with `PushOptions(context=context)` and restarts on. The push comes before the Helm step and the manifest apply, so a wait there would stop the run before the apply that can repair an unhealthy workload. `PushOptions` gets `wait: bool = True`, and `push_for_stacks` sets `wait=False`, so a `deploy-stack` push restarts the workloads and returns as it does now. `_restart` runs the wait only when `options.wait` is set, and `_plan_writes` lists the wait only when `options.restart` and `options.wait` are both set. The `push-secrets` command and `bootstrap-roadmap-key` keep `wait=True`. There is no `--no-wait` option: the only caller that needs it is the internal call of `deploy-stack`.

## Rejected alternatives

- **Log each failed command at WARNING**: 276,000 refusals in 4 days (#9210) would flood the log and hide other warnings. The set of pairs logs one line for each failure kind.
- **A `logging.Filter` subclass**: a filter holds its state outside the tier, attaches to a logger that several tiers share and needs more code for the same result. The set on the tier keeps the state with the object that knows the op and the label.
- **A deduplicating logging library**: it adds a dependency for about 10 lines that the alternatives check of 2026-12-12 found no tool for.
- **Open the breaker on a reply error**: a reply error comes from a server that answers, and `openspec/specs/valkey-cache-tier/spec.md` says a reply error does not turn the tier off. An open breaker would also hide the next command.
- **Poll `kubectl get pod` for readiness**: the push would select the pods and decide readiness itself, and `kubectl rollout status` already does that for the workload that the `restarts` row names.
- **Wait in `execute_push` after every restart**: the wait loses the workload and namespace pair of each `rollout restart` and still needs a loop. `_restart` holds both values at the restart.
- **Warn and continue when a rollout fails**: the push would report success while the new pod does not start, which is the gap of #9210.
- **Retry a failed rollout**: a retry hides a bad manifest or a bad Secret and adds a second wait.
- **Let `deploy-stack` wait**: a stack redeploy with an unhealthy existing workload would restart it, wait 180 s and stop before the Helm and manifest apply that repairs it. The only escape would be `--no-push-secrets`, which skips the whole push.
- **Reuse `DEFAULT_SUBPROCESS_TIMEOUT_SECONDS` (1800 s)**: `src/devops_cli/config/defaults.py:426` bounds a whole subprocess run and is too long for one rollout. A user setting adds a config key for a value that no operator needs to change now.

## Risks / Trade-offs

- A second refusal period in the same process logs no new WARNING, because the set holds the pair for the life of the tier. This is the scope that #9210 names: the first failure of each op and label in a process. The counter still counts each refusal, and a process restart warns again.
- A concurrent first failure of one pair can log two WARNING records. The set operation is not atomic with the log call. A duplicate warning is harmless, and the alternative is a lock on the failure path of a cache.
- A key replacement takes up to 180 s longer when the Service rollout is slow, and it stops before the delete when the rollout fails. The old key then stays on the gateway, as it does for any failed step after the mint, and a run with `--force` again ends with one key under the alias.
- A `deploy-stack` push still does not wait (decision 8), so a rollout that fails after a Secret change shows in the later steps of that run or in the next `push-secrets` run, not in the push.
- A workload that needs more than 180 s to roll out fails the push. The constant is in one place, and a later issue can raise it or add a setting if a real workload needs more time.

## Migration Plan

No data or manifest migration. The change ships in the next release. A revert of the pull request restores the debug-only log and the push with no wait.

## Open Questions

None.
