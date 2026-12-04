# Proposal: #8401

## Why

A timeout or a Ctrl+C of a sync `run_subprocess` stops only part of the child tree (#8401). A gh or git child that gets the session's token runs in a session of its own, and a timeout kills its process group. Every other child runs through `subprocess.run`, and a timeout kills only the pid of the child. A grandchild in another session survives in both cases. A nested `devops` command starts its gh and git children in new sessions, so these grandchildren become orphans. On 2026-12-04 a `gh` shim on `PATH` sent `gh api ...` back to `devops gh api ...`, and each timeout stopped one level while the next level continued with parent PID 1. Loki recorded 121,889 failed `gh` lines from one devcontainer in 24 hours, and 24 processes were alive at one time.

The sync path also records no error sample and no `SUBPROCESS_DURATION` for a timeout or for a failed checked call: `subprocess.run` raises `TimeoutExpired`, or `CalledProcessError` for `check=True`, before the record.

## What Changes

- `DefaultProcessRunner.run` starts every child through `subprocess.Popen` in `_run_child`. Only a child that gets the session's token gets a session of its own, as before.
- On any exception while the child runs, `_stop_tree` finds the descendants of the child with psutil one time, before any signal. After a Ctrl+C, the group of a child in its own session gets SIGINT and up to 0.25 s. Then the child, each found descendant and that group get SIGTERM, up to `DEFAULT_SHELL_STOP_GRACE_SECONDS` (3 s), and then SIGKILL. A grandchild in another session stops too.
- One helper records the outcome of each sync child on its span and in `SUBPROCESS_DURATION`, also for a timeout, an interrupt and a failed checked call. The runner raises `CalledProcessError` for a failed checked call after the record.
- `_run_in_own_session` and `_interrupt_group` are deleted. psutil 7.2.2 is a new runtime dependency, and `types-psutil` joins the `dev` group. Ruff rule `TID251` bans psutil outside `core/process.py`.
- The test doubles beneath the runner move off `subprocess.run` and off the private `_run_in_own_session` to `popen_answering`, a stand-in for `subprocess.Popen` in `tests/support/fakes/process.py`, or to `process_fake`. The floor gives psutil an empty process table, and the tests that need the walk of a real child tree take the new `process_table` mark.
- The stop of a child and the record of its outcome are observable, so the change has a spec delta. The change fits one pull request.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `subprocess-environment`: the requirement that a child with the token stops with its process group becomes the requirement that every child stops with its descendant tree. One new requirement gives the signal order of a stop, and one records the outcome of a sync child that times out or fails a check.

## Impact

- `src/devops_cli/core/process.py`, the comment of `DEFAULT_SHELL_STOP_GRACE_SECONDS` in `src/devops_cli/config/defaults.py`, `pyproject.toml` and `uv.lock`.
- The test doubles in `tests/support/` (`github_identity.py`, `fakes/process.py`, `fakes/github_repository.py`, `fakes/openspec.py`, `fakes/git.py`, `fakes/cluster_jobs.py`, `openspec_recording.py`, `hung_children.py`), the floor in `tests/conftest.py` and `tests/support/host_paths.py`, and the tests that used `subprocess.run` beneath the runner.
- `ARCHITECTURE.md`, `SECURITY.md`, `docs/TESTING.md` and one Status History line of ADR 0007.
- A child that ignores SIGTERM costs up to 3 s more at a stop. A descendant that exits but that no process reaps stays a zombie, and the stop waits for it until the grace ends.
- The async path (`run_async`) does not change: #8521 deletes it. The children of pydantic-ai `LocalWorkspace` do not go through the runner.

## Feasibility

- `src/devops_cli/core/process.py` on `origin/main` at release 0.285.5: `DefaultProcessRunner.run` calls `_run_in_own_session` for a token child and `subprocess.run` for every other child. `_run_in_own_session` sends SIGKILL to the group of the child, and `subprocess.run` calls `Popen.kill`, which signals only the pid of the child. Neither path reaches a grandchild in another session.
- The red tests fail on the base: a stand-in git with the token and a `sh` child with no token each leave a grandchild under `setsid` alive after the timeout; a Ctrl+C leaves the grandchild alive; a child and a grandchild that ignore SIGTERM record no `term`, and the grandchild survives; a timed-out and a failed checked call leave no `devops_cli_subprocess_duration_seconds` point and no error sample.
- psutil 7.2.2 `Process.children(recursive=True)` reads the parent pid of each process in `/proc/<pid>/stat`, and `send_signal` compares the start time of the process before it signals, so a pid that another process took gets no signal. `wait_procs` waits with a pidfd poll on Linux and raises `ValueError` for a negative timeout.
- The test floor refuses every open of `/proc` (#2165). psutil reads the process table from `psutil.PROCFS_PATH`, so the floor points it at an empty directory, as it gives the port-forward daemon an isolated `/proc`.

## Existing Tool Considered

psutil (BSD-3-Clause, https://github.com/giampaolo/psutil, maintained) walks the descendants of a process on Linux, macOS and Windows, signals each one with a check of its start time, and waits for a list of processes. The change uses it for the walk, the signals and the wait. The standard library keeps `Popen`, `communicate` and the group signals. The change deletes `_run_in_own_session` and `_interrupt_group` of `core/process.py`, and the patches of `subprocess.run` and of `_run_in_own_session` in nine test doubles.
