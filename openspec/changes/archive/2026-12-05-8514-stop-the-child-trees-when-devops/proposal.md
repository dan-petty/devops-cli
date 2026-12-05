# Proposal

## Why

When devops gets SIGTERM — a pod stop, a CI cancel, `kill` — the children that devops started run on as orphans, and their grandchildren run on too. #8401 stops the tree of a child at a timeout and at Ctrl+C, and the two SIGTERM handlers stop no child (#8514).

- Outside an attempt, `SigtermExport` (`src/devops_cli/telemetry/sigterm_export.py:56-66`) exports the buffered telemetry, then does what the previous handler did. At the CLI entry that is `SIG_DFL`, so the signal ends the process: `atexit` hooks do not run, and no child gets a signal.
- During an attempt, `sigterm_raises` (`src/devops_cli/roadmap/attempt_kill.py:81-93`) replaces that handler with `_raise_killed` (`:76-78`), which sets `SIG_DFL` and raises `AttemptKilled` in the main thread. With #8401, the child of the main thread stops as `AttemptKilled` unwinds `run_subprocess`. The children that worker threads started, such as the sync tools of pydantic-ai and the pools, run on.

In a pod the container stop ends the orphans anyway, and the gain is a graceful SIGTERM to git and gh, which remove a lock file. On a host and in the devcontainer the gain is the child trees themselves.

The change also fixes the merge of `PYDANTIC_DISABLE_PLUGINS` in `src/devops_cli/__init__.py:8-13`: it turns `1`, `true` and `__all__` into a list of names, and pydantic reads that value as a list of plugin names (`pydantic/plugin/_loader.py:33`, `:43`). The bug is latent today: `logfire-plugin` is the only installed `pydantic` plugin entry point (1 entry point in this checkout, from `importlib.metadata.entry_points(group="pydantic")`), so the list that the merge builds still turns that plugin off, and no other plugin is installed to load.

## What Changes

- The process seam records each child that `run`, `run_async`, `spawn_sandbox` and `spawn_attached` start, in one registry of `src/devops_cli/core/process.py`. A `spawn_detached` child is not recorded: it is made to outlive the command.
- `ProcessRunner.stop_children(sig)` sends `sig` to each recorded child that still runs, through that child's own object, and to each descendant that psutil finds, also one in another session. It sends SIGKILL to each survivor after the stop grace. It never waits for or reaps a direct child: it reads the end of a direct child with `os.waitid(..., os.WEXITED | os.WNOHANG | os.WNOWAIT)`.
- `refuse_new_children()` sets a module-level flag, and the four seam methods then raise `SubprocessError` with a new `ToolErrorMessages` text instead of starting a child. `reset_child_stop()` clears the registry and the flag, and the hermetic floor calls it after each test.
- `SigtermExport` stops the recorded children when its previous handler is `SIG_DFL` or None, and keeps them when it is `SIG_IGN` or a callable. It refuses a new child before the first signal, and it runs the stop and the export on two daemon threads that share one deadline, so a stalled stop never drops the export of #5916. The process then ends by SIGTERM as it did before.
- `_raise_killed` sets `SIG_DFL` first, then stops the recorded children, then raises `AttemptKilled`. The attempt path refuses no child, because the stage prepare phase checks in through `gh` after the kill.
- The new tunable `DEFAULT_CHILD_STOP_GRACE_SECONDS` of `src/devops_cli/config/defaults.py` is the stop grace. It is above the 5 s export bound of a nested devops process.
- The `PYDANTIC_DISABLE_PLUGINS` merge keeps `__all__`, `1` and `true`, and appends `logfire-plugin` only when the value does not name it. The copy of the merge in `src/devops_cli/entry.py` is deleted.

What Changes carries a delta because a command changes what it does at SIGTERM: it stops the child trees that it started, and it reports a refusal of a new child with a message. The package also changes the environment that it sets for its own process.

## Capabilities

### New Capabilities

- `package-startup-environment`: the environment that the `devops_cli` package sets in its own process before a command runs, and what each value keeps of what the caller set.

### Modified Capabilities

- `subprocess-environment`: the seam records the children that it starts, a SIGTERM stop signals their trees, a new child start is refused after the stop begins, and `spawn_detached` children run on.

## Impact

- `src/devops_cli/core/process.py`: the registry, `stop_children`, `refuse_new_children`, `reset_child_stop`, the refusal guard, and the record of the four seam methods.
- `src/devops_cli/telemetry/sigterm_export.py` and `src/devops_cli/roadmap/attempt_kill.py`: the two handlers, their module docstrings and one helper each that reads the loaded seam module.
- `src/devops_cli/config/defaults.py`: `DEFAULT_CHILD_STOP_GRACE_SECONDS`.
- `src/devops_cli/lang/en/errors.py`: the new message of `ToolErrorMessages`. No exception class changes, so `docs/ERRORS.md` does not change.
- `src/devops_cli/__init__.py` and `src/devops_cli/entry.py`: the plugin list.
- `tests/support/fakes/process.py`, `tests/conftest.py` and the test modules of the test plan.
- `ARCHITECTURE.md` and `docs/TESTING.md` name the stop and the record of the fake.
- The change starts after #8401 and after the process seam issue (#8510), which adds `spawn_attached` and starts the service_probe forward with it. The change fits one pull request.

## Feasibility

Confirmed against this checkout (Python 3.14, psutil from #8401):

- `SigtermExport` joins its export thread and then does the action of the previous handler (`src/devops_cli/telemetry/sigterm_export.py:56-66`), and `_raise_killed` sets `SIG_DFL` and raises (`src/devops_cli/roadmap/attempt_kill.py:76-78`).
- `get_process_runner()` returns a new `DefaultProcessRunner()` at each call when no runner is set (`src/devops_cli/core/process.py:1137-1143`), so the registry is module-level.
- `_run_child` starts the child with `subprocess.Popen` (`src/devops_cli/core/process.py:632`), and `_stop_tree` already walks the descendants with psutil (`:641-693`). psutil is imported by 1 module, `src/devops_cli/core/process.py` (`git grep -l "import psutil" src/`), as the `TID251` ban of #8401 requires.
- The `ProcessRunner` protocol holds 4 methods that start a child today, `run`, `run_async`, `spawn_detached` and `spawn_sandbox` (`src/devops_cli/core/process.py:788`, `:806`, `:823`, `:831`). #8510 adds the fifth, `spawn_attached`, for the service_probe forward. This change records the children of 4 of the 5 and leaves `spawn_detached` out.
- The CPython source of the interpreter confirms the reap race and the non-blocking poll: `_internal_poll` tries `_waitpid_lock` with no wait (3.14 `subprocess.py:2014`), `_try_wait` gives the owner returncode 0 after a `ChildProcessError` (`:2041-2048`), and `send_signal` calls `poll()` first (`:2235`).
- tini runs without `-g` (`Dockerfile:167`), so a SIGTERM to devops does not reach the group of the service_probe forward, and the forward must be recorded by the seam (`src/devops_cli/k8s/service_probe.py:749`, whose with-block stops it at `:770-772`).
- The grace periods fit: `terminationGracePeriodSeconds: 120` (`k8s/devops/cronjob-stage.yaml:76`) and the default 30 s of the runner Job, which sets none (`k8s/devops/cronjob-runner.yaml`).
- The pydantic loader reads `__all__`, `1` and `true` as "no plugin" and else a list of names (`pydantic/plugin/_loader.py:33`, `:43`), and 1 `pydantic` entry point is installed.

The premise holds. The one dependency is #8510: this change extends the seam that #8510 adds, and it names `spawn_attached` because the issue of this change does.

## Existing Tool Considered

The alternatives check of the issue records the verdict in-use for psutil (<https://github.com/giampaolo/psutil>, BSD-3-Clause, last activity 2026-12-01). The repository already uses psutil, and #8401 added it with its `TID251` ban. psutil gives the recursive walk, the signals and the grace wait, and the change builds no part of those. It does not give the registry of the seam, the refusal of a new child or the non-reaping check of a direct child, so this change adds those three parts in `src/devops_cli/core/process.py` and keeps psutil for the tree walk.

Internal code that the change deletes: the copy of the `PYDANTIC_DISABLE_PLUGINS` merge in `src/devops_cli/entry.py:8-13`.
