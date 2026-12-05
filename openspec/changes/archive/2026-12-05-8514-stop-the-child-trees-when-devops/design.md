# Design

## Context

Two handlers own SIGTERM, and neither stops a child today:

- Outside an attempt, `SigtermExport.__call__` (`src/devops_cli/telemetry/sigterm_export.py:56-66`) starts the export thread, joins it for `_EXPORT_SECONDS`, and then calls the previous handler, ignores the signal, or sets `SIG_DFL` and raises the signal again. At the CLI entry the previous handler is `SIG_DFL`, so the process ends at once.
- During an attempt, `sigterm_raises` (`src/devops_cli/roadmap/attempt_kill.py:81-93`) sets `_raise_killed` (`:76-78`), which sets `SIG_DFL` and raises `AttemptKilled` in the main thread. `#8401` stops the child of the main thread as `AttemptKilled` unwinds `run_subprocess` (`src/devops_cli/core/process.py:615-638`). The children of worker threads keep running.

`get_process_runner()` returns a new `DefaultProcessRunner()` for each call when no runner is set (`src/devops_cli/core/process.py:1137-1143`), so a registry on a runner instance stays empty at the handler. The registry lives in the module.

The process seam issue #8510 adds `spawn_attached`, which starts the service_probe forward (`src/devops_cli/k8s/service_probe.py:749`) in the group of the caller and stops it at the end of the with-block (`:770-772`). tini runs without `-g` (`Dockerfile:167`), so a SIGTERM to devops does not reach that group: the seam must record the forward. #8510 must land first.

## Decisions

### 1. One module-level registry, added and removed by the worker threads

`src/devops_cli/core/process.py` gains:

- `_LIVE_CHILDREN: dict[int, subprocess.Popen[Any] | asyncio.subprocess.Process]`, the child of each pid.
- `_CHILD_STOP_LOCK = threading.Lock()`, held by the worker threads for the add, the remove and the flag, and never by a handler.
- `_STOPPING: bool`, the flag of `refuse_new_children()`.

A seam method records its child after the start and removes it when the call that owns the child ends. `run` and `run_async` own their child to the end of the call. `spawn_sandbox` and `spawn_attached` hand the child to the caller, so their entry stays until the stop finds the child ended (`poll()`, or `os.waitid` for a child that its owner did not reap) or `reset_child_stop()` clears the registry.

`stop_children` copies the registry in one call, `_LIVE_CHILDREN.copy()`, and never takes `_CHILD_STOP_LOCK`: a dict copy is one operation, so an add of a worker thread cannot corrupt it, and a handler never waits on a lock that the interrupted thread can hold.

### 2. Four methods record, `spawn_detached` does not

The `ProcessRunner` protocol holds 4 methods that start a child today, `run`, `run_async`, `spawn_detached` and `spawn_sandbox` (`src/devops_cli/core/process.py:788`, `:806`, `:823`, `:831`), and #8510 adds the fifth, `spawn_attached`. `run`, `run_async`, `spawn_sandbox` and `spawn_attached` record. `spawn_detached` does not: its children are made to outlive the command, such as the port-forward daemons (`src/devops_cli/commands/k8s/networking.py:1091`), the cloudflared tunnel (`src/devops_cli/k8s/tunnel.py:246`) and the devcontainer bootstrap (`src/devops_cli/commands/devcontainer.py:983`, which #8510 moves to `spawn_detached`). The stop signals the recorded children (an allowlist), not `psutil.Process().children()`.

### 3. `stop_children` on the seam, and one module function for the handler

- `ProcessRunner.stop_children(sig: int = signal.SIGTERM) -> None` is the seam member. `DefaultProcessRunner` implements it over `_LIVE_CHILDREN`; `ProcessFake` records it.
- `stop_children(sig: int = signal.SIGTERM) -> None` at module level reads `_PROCESS_RUNNER` without `_PROCESS_RUNNER_LOCK` and calls the member, with `DefaultProcessRunner()` when it is None. The handlers call this function through the loaded module, so they take no lock.
- `refuse_new_children()` sets `_STOPPING` under `_CHILD_STOP_LOCK`.
- `reset_child_stop()` clears `_LIVE_CHILDREN` and `_STOPPING` under the same lock.
- `require_child_start_allowed()` raises `SubprocessError` with the new message when `_STOPPING` is set. The four recording seam methods call it before the start, on both runners, so the fake refuses too.

The handlers read the module, they do not import it:

```python
_PROCESS_MODULE: Final[str] = "devops_cli.core.process"

def _stop_seam_children(sig: int) -> None:
    process = sys.modules.get(_PROCESS_MODULE)
    if process is not None:
        process.stop_children(sig)
```

A process that never loaded the seam started no child, and an import in a handler could wait for the import lock that the interrupted thread holds. For the same reason the handlers call no `get_process_runner()` and log nothing.

### 4. The stop signals a direct child through its own object, and reads its end without reaping it

For each recorded child that still runs:

1. Walk the descendants first, with `psutil.Process(pid).children(recursive=True)`, before any signal: a child that ends leaves its descendants with no parent link (`_descendants` of `src/devops_cli/core/process.py:641-648` already does this).
2. Send `sig` through the child's own object: `Popen.send_signal` or `asyncio.subprocess.Process.send_signal`, with `ProcessLookupError` suppressed. Then send it to each descendant with `_signal_each` (`:651-656`).
3. Wait the stop grace for the direct children with `os.waitid(os.P_PID, pid, os.WEXITED | os.WNOHANG | os.WNOWAIT)` in a poll loop, and for the descendants with `psutil.wait_procs(descendants, timeout=remaining)`.
4. Copy the registry again, walk the descendants of each child that the copy adds, then send SIGKILL to each survivor: `child.kill()` for a direct child, `_signal_each(descendants, signal.SIGKILL)` for the descendants. A child that a worker thread recorded after the first copy gets the SIGKILL.

`os.waitid` with `WNOWAIT` does not reap, so the thread that owns the child keeps its exit code. The handler never calls `psutil.wait_procs` or `psutil.Process.wait` on a direct child: that reaps the child under the handler, and `Popen._try_wait` then gives the owner return code 0 after the `ChildProcessError` (CPython 3.14 `subprocess.py:2041-2048`). `Popen.poll()` is not enough either: it returns None while another thread holds `_waitpid_lock` (`:2014`).

### 5. The stop grace is 6 s

`DEFAULT_CHILD_STOP_GRACE_SECONDS: Final[float] = 6.0` in `src/devops_cli/config/defaults.py`, with a comment that says why. A nested devops process exports for up to `_EXPORT_SECONDS` = 5 s (`src/devops_cli/telemetry/sigterm_export.py:38`), so the SIGKILL comes after that export and its margin. Two packages read the value, `devops_cli.core.process` and `devops_cli.telemetry.sigterm_export`, so it is a `DEFAULT_` name in `config/`.

The stop grace, the 3 s tree stop of the main-thread child (`DEFAULT_SHELL_STOP_GRACE_SECONDS`) and the result line fit in the grace period of the stage Job, 120 s (`k8s/devops/cronjob-stage.yaml:76`), and in the default 30 s of the runner Job, which sets none (`k8s/devops/cronjob-runner.yaml`), where fix-checks runs.

### 6. `SigtermExport`: two threads, one deadline, and the refusal before the first signal

`__call__` decides from `self.previous` before a thread starts:

- `stop = self.previous is None or self.previous == signal.SIG_DFL`. Only that branch ends the process; `SIG_IGN` and a callable leave it running, so the handler before owns the next step.
- When `stop`, it calls `refuse_new_children()` before the first signal, so no child starts between the copy of the registry and the signals.
- It starts the export thread, as today, and the stop thread when `stop`, both daemon threads. One deadline is `time.monotonic() + (DEFAULT_CHILD_STOP_GRACE_SECONDS if stop else _EXPORT_SECONDS)`, and the handler joins each thread for the time left. A stop that stalls never delays the export, and the handler still waits long enough for the SIGKILL of a survivor.
- Then the previous-handler branch of `:62-66` runs unchanged.

The export thread keeps its own bound of `_EXPORT_SECONDS` inside `flush_tracer`. The requirement "SIGTERM exports the telemetry before the process stops" (`openspec/specs/otlp-export/spec.md:84`) stays true and gets no delta: the handler still exports first and still does what the handler before it did, and the stop runs beside the export, not before it.

### 7. `_raise_killed`: `SIG_DFL`, the stop, then `AttemptKilled`

`_raise_killed` keeps `signal.signal(signal.SIGTERM, signal.SIG_DFL)` first, so a second SIGTERM ends the process at once. Then it calls `stop_children(signal.SIGTERM)` through the loaded module, so the children of worker threads get the signal before `AttemptKilled` reaches the caller. Then it raises.

The attempt path calls no `refuse_new_children()`: after a kill of class `deadline` the stage prepare phase calls `deadline_end` and then `check_in`, and the store writes through `run_gh` (`src/devops_cli/roadmap/stage/stage_job_phases.py:482-488`). A refusal would turn that write into a `SubprocessError`. A child that starts after the stop keeps running, and the pod stop ends it.

The attempt stop runs in the main thread and waits up to the grace. The result line of the step is written after it, inside the grace period of the Job.

### 8. The refusal message is a message, not an exception class

`ToolErrorMessages` (`src/devops_cli/lang/en/errors.py:331`) gains one field:

```python
child_start_refused: str = "Cannot start a child: devops stops its children for SIGTERM."
```

No exception class is added, so `docs/ERRORS.md`, which lists the classes, does not change. `require_child_start_allowed()` reads the catalog lazily (`from devops_cli.lang import ERRORS`), as the token lookup of `core/process.py:379` does, so the start of a command that reads help loads no catalog.

### 9. The pydantic plugin list keeps the value that turns every plugin off

`src/devops_cli/__init__.py:8-13` merges `logfire-plugin` into `PYDANTIC_DISABLE_PLUGINS`. pydantic reads `__all__`, `1` and `true` as "no plugin" and every other value as a comma-separated list of entry point names (`pydantic/plugin/_loader.py:33`, `:43`), so the current merge turns `1` into `1,logfire-plugin`, which names no `1` plugin and loads every other one. The merge keeps the three values as they are, and appends `,logfire-plugin` only when the value names no `logfire-plugin`. The copy of the merge in `src/devops_cli/entry.py:8-13` is deleted: Python runs the package `__init__.py` before `entry.py`, so the copy changes nothing. The bug is latent, because `logfire-plugin` is the only installed `pydantic` entry point.

## The fake

`ProcessFake` (`tests/support/fakes/process.py`) gains:

- `children: list[FakeChild | FakeSandboxProcess]`, the children that the four recording methods started, and `stop_signals: list[tuple[int, int]]`.
- `stop_children(sig: int = signal.SIGTERM)`: for each child that still runs (`returncode is None`), append `(pid, sig)` to `stop_signals` and call its `send_signal(sig)`.
- The record in `run`, `run_async` and `spawn_attached` of the child that `ProcessAnswer.process` gives, and in `spawn_sandbox` of the `FakeSandboxProcess` that it returns. `spawn_detached` records none.
- `require_child_start_allowed()` at the start of the four methods, so the refusal of the flag reaches the fake.
- `reset()` clears `children` and `stop_signals`.

A new `FakeChild` double holds `pid`, `returncode`, `signals`, `send_signal`, `kill`, `terminate` and `poll`, as `FakeSandboxProcess` does without the OS pipes.

`tests/conftest.py:111` becomes `("reset_github_token", "reset_process_runner", "reset_child_stop")`, so the hermetic floor clears the registry and the flag after each test. A test sets the flag only through `refuse_new_children()` or through the handler, never through a private name (ADR 0007:10).

## Limits

- The walk by parent pid misses a grandchild that was already orphaned before the walk.
- A fork between the walk and the signal can escape, unless the process stays in the group of a child in its own session.
- During an attempt, a worker thread can start a child after the stop. The pod stop ends that child.
- `Popen.send_signal` polls first, and its `poll()` returns None while another thread holds `_waitpid_lock` (`subprocess.py:2014`), so a signal can reach a pid that ended in that window. psutil guards the descendants with the start time of the process.
- The attempt stop blocks the main thread for up to the stop grace. A future grace must stay well below the 30 s default of the runner Job.

## Rejected alternatives

- **A registry on the runner instance.** `get_process_runner()` returns a new `DefaultProcessRunner()` at each call when no runner is set (`src/devops_cli/core/process.py:1137-1143`), so the handler would find an empty registry.
- **Stop `psutil.Process().children()` with no allowlist.** It would signal a `spawn_detached` child, which is made to outlive the command (`src/devops_cli/commands/k8s/networking.py:1091`, `src/devops_cli/k8s/tunnel.py:246`).
- **Wait with `psutil.wait_procs` or `psutil.Process.wait` on a direct child.** It reaps the child under the handler, and `Popen._try_wait` then gives the owner return code 0 (CPython 3.14 `subprocess.py:2041-2048`), so a step would read a stopped child as a success.
- **Read the end of a direct child with `Popen.poll()`.** `poll()` returns None while another thread holds `_waitpid_lock` (`subprocess.py:2014`), so the stop would wait the full grace for a child that ended.
- **Signal the process group of a recorded child.** A `spawn_attached` child is in the group of the caller (`src/devops_cli/k8s/service_probe.py:749`), so `os.killpg` would signal devops itself. tini runs without `-g` (`Dockerfile:167`), so the group holds no other recorded child.
- **Stop the children for every previous handler.** `SIG_IGN` and a callable leave the process running (`src/devops_cli/telemetry/sigterm_export.py:62-66`), so the stop would signal the children of a live process.
- **Refuse new children on the attempt path.** The stage prepare phase checks in through `gh` after `AttemptKilled` (`src/devops_cli/roadmap/stage/stage_job_phases.py:482-488`), and the refusal would raise `SubprocessError` there.
- **Always append `logfire-plugin` to the plugin list.** pydantic reads `1,logfire-plugin` as the names `1` and `logfire-plugin` (`pydantic/plugin/_loader.py:33`, `:43`), so every plugin but logfire loads.
- **Stop only the child of the main thread that `AttemptKilled` unwinds.** `_raise_killed` raises in the main thread (`src/devops_cli/roadmap/attempt_kill.py:76-78`), and `_stop_tree` stops only the child of the `run_subprocess` call that the exception unwinds (`src/devops_cli/core/process.py:615-638`), so a child of a worker thread would keep running.

## Open questions

- #8510 must land first and must name the attached start `spawn_attached`, with a `subprocess.Popen` in the group of the caller, as the issue of this change requires. If it names the member otherwise, the change follows that name and changes nothing else.
- The grace of 6 s is a decision of this change: it is above the 5 s export of a nested devops process, and it keeps the stop, the 3 s tree stop and the result line below the 30 s default of the runner Job.
