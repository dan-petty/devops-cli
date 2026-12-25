# Design

## Context

See `proposal.md` for why the two removals fail silently. The state that shapes the approach:

- `DockerEngineService.remove_container` (`src/devops_cli/docker/engine.py:762-767`) calls `self.client().api.remove_container(container_id, force=force)` and catches every `Exception` with a debug record. `stop_container` (`:769-782`) calls `api.remove_container` itself; the change does not alter that method.
- `WorkloadSandboxEngine._terminate_container` (`src/devops_cli/sandbox/engine.py:491-498`) first calls `engine.stop_container`; on `DockerError` it writes a debug record and calls `engine.remove_container`. `stop` (`:472-488`) calls `_terminate_container` and only then writes `STOPPED` through `registry.update_instance_status`.
- The other `remove_container` callers are cleanup boundaries: `WorkloadSandboxRunner.run` (`src/devops_cli/docker/sandbox.py:270-283`) in a `finally`, `WorkloadSandboxEngine._spawn_container` (`src/devops_cli/sandbox/engine.py:393-406`) after a failed `container.start()`, and `WorkloadSandboxEngine.deploy` (`:375-386`) in its `except BaseException` rollback.
- `execute_chaos_experiment` (`src/devops_cli/k8s/chaos.py:30-131`) discards `run_subprocess(del_cmd, check=False)` at `:91`, then sleeps, checks `kubectl rollout status`, and prints the passed line when the rollout exits 0. The command `chaos_cmd` (`src/devops_cli/commands/k8s/diagnostics.py:315-376`) emits a serialized result and returns before it checks `recovered_successfully` (`:368-376`).
- Offline tests drive the Docker edge with `DockerEngineFake` (`tests/support/fakes/docker_engine.py`) and the process edge with `ProcessFake` (`tests/support/fakes/process.py`). The Docker fake can fail a named call with any exception through `fail(name, error)`, and the process fake answers a command by matcher with a `ProcessAnswer`.

Sample source: https://github.com/moby/moby/blob/master/daemon/delete.go#L44 returns HTTP 409 with `removal of container %s is already in progress` for a concurrent removal, and the docker SDK maps a 404 to `docker.errors.NotFound` (`https://docker-py.readthedocs.io/en/stable/api.html`). The first test of `remove_container` uses this captured explanation `removal of container busy is already in progress` with an `APIError` whose response status is 409, and a 500 `APIError` with explanation `server error`.

## Goals / Non-Goals

**Goals:**

- A container removal that did not happen produces a typed error from `remove_container`, except for a container that is absent or whose removal is already in progress.
- `devops sandbox stop` keeps the previous status and exits 1 on a failed removal. With `--all`, it also stops the sandboxes that remain.
- `devops sandbox stop` still stops an entry that has no container, and frees its host ports.
- Every cleanup caller of `remove_container` logs a warning and keeps the original failure; the reporting stop path propagates.
- `devops k8s chaos` stops before the rollout check when `kubectl delete` fails, reports 0 affected pods, and exits 1 in every output format.
- The new tests for the defect cases fail on the tree before the change.

**Non-Goals:**

- No change to `stop_container`, to normal `sandbox stop` success, to the port allocation or registry format, or to the chaos experiment's success path.
- No new error class, message catalog entry, option, setting, or dependency.
- No change to Kubernetes manifests, RBAC, or the dry-run plans.

## Decisions

### `remove_container` accepts only a missing container and a removal in progress

Add a module-level predicate in `src/devops_cli/docker/engine.py`, around line 100 beside the payload projection helpers, that returns true for exactly two results:

```python
def _removal_complete(exc: BaseException) -> bool:
    from docker.errors import NotFound

    if isinstance(exc, NotFound):
        return True
    response = getattr(exc, "response", None)
    explanation = str(getattr(exc, "explanation", "") or "")
    return (
        getattr(response, "status_code", None) == 409
        and explanation.startswith("removal of container ")
        and explanation.endswith(" is already in progress")
    )
```

`remove_container` then calls the API in a `try` block and, in `except Exception as exc`, returns only when `_removal_complete(exc)` is true and otherwise raises:

```python
raise DockerEngineError(
    f"Container removal failed: {exc}", container_id=container_id
) from exc
```

The change removes `# noqa: BLE001` from `remove_container`. The new handler raises from `exc`, so BLE001 has no hit there, and RUF100 refuses the unused directive. `NotFound` is imported inside the predicate, as `pull_image` imports `ImageNotFound` inside its method (`src/devops_cli/docker/engine.py:855`), so module import keeps no eager docker dependency. The 409 message is the text from Docker Engine `daemon/delete.go:44`; a 409 that says a container is running (for example `cannot remove container ...: container is running`) is not accepted and raises.

### The engine raises, and the command goes on with the next target

Add no catch to `_terminate_container` or to `WorkloadSandboxEngine.stop`. When `stop_container` fails, `_terminate_container` calls `remove_container`. The new `DockerEngineError` leaves `stop` before `update_instance_status`, so the registry keeps the previous status.

One loop in `src/devops_cli/commands/sandbox.py:296-303` handles the one target or, with `--all`, each registry entry. The loop catches `DockerError` for each target, keeps its text and goes on with the next target. After the loop, the command raises one `SandboxError` that names each failed target:

```python
failures: list[str] = []
for target in stop_targets:
    try:
        ...
    except SandboxNotFoundError as exc:
        print_error(f"Cannot stop '{target}': {exc}")
    except DockerError as exc:
        failures.append(f"Cannot stop '{target}': {exc}")
if failures:
    raise SandboxError("; ".join(failures))
```

The wrapper of `new_typer()` prints that error in one line, shows text in square brackets as text, and exits 1 (`src/devops_cli/core/cli.py:593-604`). This obeys `openspec/specs/command-error-exit/spec.md:24`: no command module reports a `DevOpsCLIError` itself. `CONTRIBUTING.md:33` lets a command catch such an error only to recover from it. The loop recovers, because it stops the sandboxes that remain. The branch of `SandboxNotFoundError` does not change.

### An entry without a container needs no removal

`deploy` registers a `PENDING` entry with `container_id=""` before it pulls the image (`src/devops_cli/sandbox/registry.py:217-226`). A deploy that the system kills during the pull runs no rollback and leaves that entry with its reserved host ports. The SDK raises `docker.errors.NullResource` for an empty ID, and `_removal_complete` does not accept that error. `WorkloadSandboxEngine.stop` therefore skips the removal:

```python
if inst.container_id:
    self._terminate_container(inst.container_id, timeout=timeout)
```

`stop` then writes `STOPPED`. `get_allocated_host_ports` counts only `PENDING` and `RUNNING` entries (`src/devops_cli/sandbox/registry.py:180-193`), so the ports are free.

### Cleanup callers catch the new error, warn, and preserve the original failure

Each cleanup boundary wraps its removal call in `try ... except DockerError as removal_exc` and writes one warning with `exc_info=True`, as `CONTRIBUTING.md` requires for a caught error:

```python
logger.warning(
    "Failed to remove sandbox container %s during cleanup: %s",
    container_id,
    removal_exc,
    exc_info=True,
)
```

The catch uses the name `removal_exc`, not `exc`, because Python deletes an `except ... as` name at the end of its block. In `_spawn_container` and `deploy` the outer handler binds the original failure to `exc` and uses it after the removal call, so a second `as exc` would leave that name unbound and break the re-raise and the wrap.

- `WorkloadSandboxRunner.run` (`src/devops_cli/docker/sandbox.py:283`): wrap the `engine.remove_container` in its `finally`. The function still returns its `WorkloadSandboxResult`, including the timeout exit code and stderr built at `docker/sandbox.py:274-281` when `_collect_output` failed.
- `WorkloadSandboxEngine._spawn_container` (`src/devops_cli/sandbox/engine.py:402`): wrap `engine.remove_container` in the `except Exception` block with the distinct `removal_exc` name, then raise the present `SandboxError("Failed starting sandbox container: ...")` from the outer `exc` as before.
- `WorkloadSandboxEngine.deploy` (`src/devops_cli/sandbox/engine.py:380`): wrap `_terminate_container(container_id, timeout=1)` in `try ... except DockerError as removal_exc`, then remove the registry entry and re-raise or wrap the original `exc` as the method already does (`:381-385`). This preserves the deploy error instead of replacing it with a removal error.

The warning names the container and the cause, and no cleanup path logs an ERROR because the program continues. `_terminate_container` itself stays free of a catch for this purpose; only its `stop` caller reports the removal.

### Chaos stops at the delete result and reports zero pods in every format

In `src/devops_cli/k8s/chaos.py`, capture the delete result:

```python
del_res = run_subprocess(del_cmd, check=False)
if del_res.returncode != 0:
    detail = del_res.stderr.strip() or del_res.stdout.strip()
    print_error(
        f"Chaos experiment failed: could not delete pod '{target_pod}': {detail} "
        "(0 pods affected).",
        safe=True,
    )
    return ChaosExperimentResult(
        experiment_name=experiment_name,
        target_deployment=target_deployment,
        namespace=namespace,
        duration_seconds=duration_seconds,
        pods_affected=0,
        recovered_successfully=False,
        details={"error": "pod_delete_failed", "delete_error": detail},
    )
```

`safe=True` keeps text in square brackets, because the message quotes kubectl. An admission webhook can put its reason in such brackets.

This returns before `clock.sleep` at `chaos.py:94` and before `kubectl rollout status` at `:99-109`, so no pass line prints and no rollout call runs. The result keeps the same `pods_affected` field that JSON and YAML serialization expose. In `chaos_cmd`, remove the `return` after `emit_serialized(result.model_dump(), resolved)` (`src/devops_cli/commands/k8s/diagnostics.py:373-374`). The present check `if not result.recovered_successfully: raise typer.Exit(1)` (`:376-377`) then applies to the table output and to the serialized output.

The chaos command prints its own `print_error` message in `execute_chaos_experiment`; no new `DevOpsCLIError` is raised because the command must report a serialized result with `pods_affected=0` in non-table formats, and the existing failure path for a non-recovering experiment uses `typer.Exit(1)`.

### Tests use the fake's existing scripted failures

Add a public `docker_api_error(status_code: int, explanation: str, path: str = "/containers/sandbox") -> docker.errors.APIError` helper in `tests/support/fakes/docker_engine.py` beside `_api_error` (`:91`). It builds `docker.errors.NotFound` for 404 and `docker.errors.APIError` otherwise, with a `requests.Response` whose `status_code` and reason match the real SDK error shape. The first removal test uses the 409 explanation `removal of container busy is already in progress` from the sample source and a 500 explanation `server error`. Existing `fail("api.remove_container", error)` then scripts the fake; the absent case keeps the existing `test_remove_container_tolerates_already_reaped` (`tests/docker/test_engine_containers.py:132`), which relies on `find_container` raising `NotFound`.

The test of `--all` registers two sandboxes and scripts both failures with `times=1`, so only the first removal fails. The test of an entry without a container registers it with `SandboxRegistry.reserve_and_register_pending`. It scripts `docker.errors.NullResource("Resource ID was not provided")` for `api.stop` and `api.remove_container`, because the fake answers `NotFound` for an empty ID and the SDK does not.

The cleanup tests use `caplog.at_level(logging.WARNING, logger=...)` and the fake's failure of `api.remove_container` with the 500 error:

- `WorkloadSandboxRunner.run` with no scripted container exit raises the fake's `ReadTimeout` on `container.wait`; `_collect_output` catches it and sets `CONST_SANDBOX_TIMEOUT_EXIT_CODE` = 124 (`src/devops_cli/config/constants.py:3128`). The failing removal in the `finally` must log a warning and still return 124.
- `_spawn_container` with a failed `container.start` and a failed removal must raise `SandboxError("Failed starting sandbox container: ...")` and log the warning.
- Deploy rollback needs a failure after `_spawn_container` returns and before the deploy succeeds. A test-local subclass of `SandboxRegistry` whose `update_instance` raises `OSError("registry update failed")` is passed to `WorkloadSandboxEngine(registry=...)`; the test asserts that the deploy raises `SandboxError` for that original failure, the registry holds no instance, and the removal failure logged a warning. This is an injected subclass of an existing constructor dependency, not a patch of a product module.

For chaos, `ProcessFake` answers `get` with `pod/web-app-123`, `delete` with return code 1 and a stderr that holds text in square brackets, and `rollout` with return code 0. The function test asserts the result fields and that `ProcessFake.calls` holds no rollout call. The CLI tests run the same answers through the shared `cli` fixture and the `clock` fake: table output exits 1, prints the full kubectl error and `0 pods affected`, and does not print `Resilience experiment passed`; `--format json` exits 1 and its serialized result has `pods_affected` 0 and `recovered_successfully` false. The present `print_info` lines come before the object in stdout, so the test reads the JSON from the first `{`.

## Rejected alternatives

- **Accept every error in `remove_container` as before and add a check only in `sandbox stop`.** Rejected: the other three `remove_container` callers would still lose the removal result silently, and the requirement asks each caller to have a decided behavior. Evidence: `git grep -n "engine.remove_container(" -- src/devops_cli` prints 3 caller lines.
- **Raise for every removal error, including `NotFound`.** Rejected: repeated cleanup and a concurrent external removal would report a false failure; `tests/docker/test_engine_containers.py:132` already treats an absent container as a completed removal, and a container already being removed is the same state (Docker Engine `daemon/delete.go:44`).
- **Treat a 409 with `container is running` as done.** Rejected: that conflict leaves the container present; only the `removal of container ... is already in progress` message names a removal that is under way, as `daemon/delete.go:44` emits it.
- **Let the first failed removal end `sandbox stop --all`.** Rejected: the registry keeps its order (`src/devops_cli/sandbox/registry.py:138-163`), so each later run fails at the same entry. In a probe with two sandboxes, a loop that ended at the first failure left the second sandbox `running`. The code of today stops that second sandbox.
- **Print each failure in the loop and raise `typer.Exit(1)`.** Rejected: `openspec/specs/command-error-exit/spec.md:24` says that no command module reports a `DevOpsCLIError` itself. In a probe, the command result of that form had the error class `_OTHER`, and the result of the typed error had `SandboxError`.
- **Accept `NullResource` in `_removal_complete`.** Rejected: an empty ID tells nothing about a container, so `remove_container` must not report a completed removal for it. Only `stop` knows from the entry that no container is recorded (`src/devops_cli/sandbox/registry.py:219`).
- **Let the removal error replace the original error at cleanup callers.** Rejected: the cleanup runs because an earlier failure is already propagating (`src/devops_cli/docker/sandbox.py:274-283`, `src/devops_cli/sandbox/engine.py:375-385`, `:397-405`); replacing it hides the cause of the stop or deploy failure.
- **Raise `ChaosExecutionError` from `execute_chaos_experiment` on a failed delete.** Rejected: the command must report `pods_affected=0` in JSON and YAML results, and the command's existing failed-experiment path returns a `ChaosExperimentResult` and exits 1 in `chaos_cmd` (`src/devops_cli/commands/k8s/diagnostics.py:376`). An exception would remove the serialized result and its zero count.
- **Continue to the rollout check after a failed delete.** Rejected: no pod was deleted, so a healthy rollout is the shape the issue describes as a false pass (`src/devops_cli/k8s/chaos.py:91-112`).

## Risks / Trade-offs

- [The daemon's 409 explanation text is matched as a string.] → The text comes from Docker Engine `daemon/delete.go:44`; a daemon that words it differently makes `remove_container` raise, which is the safe direction because the container may still be present. The 404 class check stays typed through `docker.errors.NotFound`.
- [A cleanup warning can appear during a stopped container run.] → It appears only when the daemon refuses the removal after the original work ended or failed; the warning names the container and the daemon error, and the original result or exception stays unchanged.
- [Chaos now exits 1 for a failed rollout, and for a deployment with no matching pod, in JSON and YAML output as well as table output.] → The table path already exits 1 on `recovered_successfully=False` (`src/devops_cli/commands/k8s/diagnostics.py:376`); the serialized path now follows the same contract and keeps the result when it fails.
- [A deploy that the system kills after `containers.create` and before `update_instance` leaves a container that its entry does not name.] → `stop` marks that entry `STOPPED`, as the code of today does. The container gets no name and no label of the entry (`src/devops_cli/sandbox/engine.py:277-332`), so `stop` cannot find it. This change does not alter that case.
