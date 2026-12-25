# Proposal

## Why

`devops sandbox stop` marks an instance `STOPPED` even when both the container stop and the container removal fail. `_terminate_container` calls `remove_container` after a failed stop (`src/devops_cli/sandbox/engine.py:491`), and `remove_container` catches every error and writes only a debug log (`src/devops_cli/docker/engine.py:762-767`). The container can still run while the registry no longer shows it as active. `devops k8s chaos` ignores the exit code of `kubectl delete` (`src/devops_cli/k8s/chaos.py:91`), waits for a rollout that is healthy because no pod was deleted, and prints "Resilience experiment passed". Both commands report a removal that did not occur (#11309).

## What Changes

- `DockerEngineService.remove_container` treats only two results as a completed removal: the container does not exist (`docker.errors.NotFound`), and the daemon refuses the removal because a removal of that container is already in progress (HTTP 409 with `removal of container <name> is already in progress`). It raises `DockerEngineError` with `Container removal failed` and the container ID for every other error. It no longer drops the error in a debug log.
- `devops sandbox stop` keeps the previous instance status and exits 1 when the container is not removed. `WorkloadSandboxEngine.stop` raises the removal error before `update_instance_status` sets `STOPPED`. The command raises a `SandboxError` that holds the removal error and the instance ID or the name that the user gave. With `--all`, it holds the instance ID.
- `devops sandbox stop --all` goes on with the next sandbox after a failed removal. At the end, it reports each failed removal and exits 1.
- `WorkloadSandboxEngine.stop` requests no stop and no removal for an entry with an empty `container_id`. It sets `STOPPED`, which frees the reserved host ports. Without this rule, the new error makes a `PENDING` entry of a killed deploy impossible to stop.
- Every other caller of `remove_container` has a decided behavior. The three best-effort cleanup callers catch the new error, log a warning with the cause, and continue without replacing the original failure: the `finally` of `WorkloadSandboxRunner.run` (`src/devops_cli/docker/sandbox.py:283`), rollback of a failed container start in `WorkloadSandboxEngine._spawn_container` (`src/devops_cli/sandbox/engine.py:402`), and rollback of a failed deploy in `WorkloadSandboxEngine.deploy` (`src/devops_cli/sandbox/engine.py:380`). The reporting path, `WorkloadSandboxEngine.stop` through `_terminate_container` (`src/devops_cli/sandbox/engine.py:498`), propagates the error.
- `devops k8s chaos` stops when `kubectl delete` returns a non-zero exit code, before the wait and the rollout check. It reports an error with the pod name, the kubectl error and `0 pods affected`, returns a result with `pods_affected=0`, `recovered_successfully=False` and details key `error: pod_delete_failed`, and exits 1 in table, JSON and YAML output.
- Tests cover each case: an unexpected removal error raises; absent and in-progress removals return; a failed stop and removal keeps the old status and exits 1; `--all` goes on after a failed removal; an entry without a container stops; each cleanup caller warns and keeps its original failure; a failed `kubectl delete` reports 0 pods, reports no pass, and exits 1.
- A consumer observes the change: commands that reported success now report an error and exit 1. The change therefore carries spec deltas for the new capabilities `sandbox-removal` and `k8s-chaos`.
- The change fits one pull request.

## Capabilities

### New Capabilities

- `sandbox-removal`: what `DockerEngineService.remove_container` accepts as a completed removal, and how `devops sandbox stop` and the cleanup callers of the sandbox report or tolerate a removal error.
- `k8s-chaos`: what `devops k8s chaos` does when its pod deletion fails.

### Modified Capabilities

None.

## Impact

- Code: `src/devops_cli/docker/engine.py`, `src/devops_cli/docker/sandbox.py`, `src/devops_cli/sandbox/engine.py`, `src/devops_cli/commands/sandbox.py`, `src/devops_cli/k8s/chaos.py`, `src/devops_cli/commands/k8s/diagnostics.py`.
- Tests: `tests/docker/test_engine_containers.py`, `tests/docker/test_sandbox.py`, `tests/sandbox/test_sandbox_engine.py`, `tests/commands/test_sandbox_lifecycle.py`, `tests/k8s/test_k8s_logs_diff_chaos.py`, and the public error helper in `tests/support/fakes/docker_engine.py`.
- No new dependency, option, setting, manifest or message catalog entry. The command change runs `uv run devops docs generate`; no help text changes, so `docs/` keeps its present text unless the generator reports a diff.

## Feasibility

**Premise verdict:** holds

The tree of `main` at `694b0c907` holds both defects as the issue states them. The probes ran in this checkout (`openspec --version` 2.4.1, `uv run ruff --version` 0.17.8, `docker` 7.2.0):

- `src/devops_cli/docker/engine.py:762-767`: `remove_container` catches `Exception`, writes `logger.debug`, and returns `None`.
- `src/devops_cli/sandbox/engine.py:477-488`: `stop` calls `_terminate_container` and then `update_instance_status(..., STOPPED)`; `src/devops_cli/sandbox/engine.py:491-498` catches `DockerError` from `stop_container`, writes debug, and calls `remove_container`. `tests/sandbox/test_sandbox_engine.py:179` asserts `STOPPED` after a failed graceful stop.
- `src/devops_cli/commands/sandbox.py:296-303`: the loop of the stop command catches only `SandboxNotFoundError`. If the loop does not change, the new error ends it, and `--all` does not reach the sandboxes that remain. The registry keeps its order (`src/devops_cli/sandbox/registry.py:138-163`), so each later run ends at the same entry.
- `src/devops_cli/sandbox/registry.py:217-226`: a deploy registers a `PENDING` entry with `container_id=""` and its host ports before it pulls the image. A probe of `docker` 7.2.0 with an empty ID gives `docker.errors.NullResource: Resource ID was not provided` for `stop` and for `remove_container`. That error is not `NotFound` and has no `response`. `git grep -n "remove_instance(" -- src` prints the definition and one caller, the deploy rollback (`src/devops_cli/sandbox/engine.py:381`), so only `stop` can free the ports of that entry.
- `src/devops_cli/k8s/chaos.py:91-93`: `run_subprocess(del_cmd, check=False)` discards the result, then `clock.sleep` and `kubectl rollout status` run; `src/devops_cli/k8s/chaos.py:105-112` prints `Resilience experiment passed` when the rollout exits 0.
- The method has 3 callers in `src/`: `git grep -n "engine.remove_container(" -- src/devops_cli` prints `src/devops_cli/docker/sandbox.py:283`, `src/devops_cli/sandbox/engine.py:402` and `src/devops_cli/sandbox/engine.py:498`. `git grep -n "_terminate_container" -- src tests` prints 2 calls (`sandbox/engine.py:380` deploy rollback, `:483` stop) and the definition at `:491`. The direct `api.remove_container` calls at `docker/engine.py:765` and `:776` are not calls to the method.
- The accepted error forms were captured with `docker` 7.2.0: a 404 gives `docker.errors.NotFound` with `status_code` 404 and explanation `No such container: gone`; a 409 gives `docker.errors.APIError` with explanation `removal of container busy is already in progress`; a 500 gives `docker.errors.APIError` with explanation `server error`. Docker Engine `daemon/delete.go:44` returns the conflict `removal of container %s is already in progress`.
- `tests/support/fakes/docker_engine.py:939-947` removes a present container and `find_container` (`:804-813`) raises `docker.errors.NotFound` for an absent one, so the fake drives the absent case; `fail("api.remove_container", ...)` (`:641-643`) drives the in-progress and server-error cases.

## Existing Tool Considered

The alternatives block of #11309 records `none`: no external tool or library covers this internal error propagation. The `docker` SDK already supplies the error types (`docker.errors.NotFound` and `docker.errors.APIError`), and `kubectl` runs through the existing `run_subprocess` seam. The change uses those open interfaces and builds only the error classification and reporting inside this repository. Written cost: about 2k-4k tokens to write, keep and fix until it matches a tool, and under 1 hour of elapsed time. Internal code deleted: none; the debug-only suppression in `remove_container` and the discarded result of `kubectl delete` are replaced.
