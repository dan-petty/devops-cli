---
status: accepted
date: 2026-12-04
decision-makers: [owner]
issue: 8501
body-hash: 30b502e96cf949bf172fcdcd785beb54db692e7e7dfc1b845b9c7b7cfd384c9b
---

# Open tools own child stops, retries, sub-tasks and deadlines

## Context and Problem Statement

devops-cli stops children, retries calls, runs sub-tasks and keeps deadlines with much custom code. `core/process.py` has about 1,400 lines. At a timeout it kills one process group only, so a nested devops child leaves its git and gh children as orphans (#8401). 41 files hold retry code, and the 11 files that use tenacity build it in 11 ways. Some poll loops read `time.monotonic`, which the clock seam does not control. Thread pools drop the trace context, MCP tool calls run on daemon threads that a timeout cannot stop, and sync code starts its own event loops. Which open tool owns each concern?

## Decision Drivers

- AGENTS.md rule 3: name the open tool first, and build only with a stated cost.
- ADR 0007: one seam per edge. Each tool runs behind an existing seam: `ProcessRunner`, `core.clock`, the HTTP entry, `KubernetesService` or the model fake.
- Reputable, maintained, permissive dependencies. Prefer a dependency that is already pinned.
- One module imports each tool, so the tool stays replaceable.
- No new seam, no compensating code and no product code that detects tests.

## Considered Options

- **Child stop: stdlib `subprocess` behind `ProcessRunner`, with psutil for the descendant walk, the signals and the grace wait**: chosen.
- **Child stop: process groups only (`os.killpg`)**: rejected, because a nested devops child starts git and gh in new sessions, and the group kill misses them.
- **Child stop: pidfd with the process-group flag as the main tool**: rejected, because Python 3.14 has no constant for the flag, it needs Linux 6.9, and a state file cannot hold a pidfd.
- **Child stop: an async subprocess API (anyio or asyncio) for every child**: rejected, because anyio `Process.aclose` kills only the leader and sends no group signal.
- **Child stop: `prctl(PR_SET_CHILD_SUBREAPER)`, so that orphans stay in the tree**: rejected, because devops must then reap them, and a `waitpid(-1)` reap makes `subprocess` read a failed child as exit 0; tini reaps in the images (#8414).
- **Child stop for agent commands: the pydantic-ai `LocalWorkspace` group SIGKILL**: chosen.
- **Locks: filelock `FileLock`**: chosen.
- **Locks: hand-written `fcntl.flock` wrappers**: rejected, because filelock gives the same lock with thread re-entry and deadlock detection.
- **Retries: tenacity built per call with `sleep=clock.sleep`, the pydantic-ai HTTPX2 tenacity transports for HTTP, and the gidgethub rate-limit hook for the GitHub session**: chosen.
- **Retry-After: urllib3 `Retry.parse_retry_after` in one leaf module**: chosen.
- **Retries: stamina**: rejected, because it wraps tenacity, which the project already pins, and adds a dependency.
- **Retries: one project preset module for every site**: deferred until three or more sites share one policy.
- **Provider SDK retries on top of the transport**: rejected, because they multiply the attempts; pydantic-ai `ModelSettings['max_retries'] = 0` turns them off.
- **Sub-tasks: stdlib `ThreadPoolExecutor` through `ContextPropagatingThreadPoolExecutor`, and `threading.Thread(context=copy_context())`**: chosen.
- **Sub-tasks: the anyio worker threads of FastMCP and pydantic-ai for sync tools, and FastMCP component visibility for lazy tool domains**: chosen.
- **Sub-tasks: one child process through the process seam for each MCP tool call**: chosen.
- **Sub-tasks: asyncio task groups, own event loops and token buckets inside sync code**: rejected, because each call needs a new loop and a thread bridge.
- **Sub-tasks: the interpreter flag that makes every thread inherit the context**: rejected, because it also changes threads that must start empty.
- **File watch: watchfiles**: rejected, because directory events fail the manifest and review filters, and WSL polls anyway.
- **Deadlines: pydantic-ai `Agent.run(timeout=)` and `run_sync(timeout=)`, which raise `RunTimedOut`**: chosen.
- **Deadlines: tenacity stops that read `core.clock.monotonic`, in `core/polling.py`**: chosen.
- **Deadlines: tenacity `stop_after_delay` and `stop_before_delay` as shipped**: rejected, because they read `time.monotonic`, which time-machine does not fake.
- **Deadlines: the waits of the external tools (`kubectl delete --wait`, `kubernetes.watch.Watch` resume, Helm `--wait`)**: chosen.
- **Deadlines: a deadline library for sync code**: rejected, because no maintained library carries deadlines through sync calls; `min(limit, remaining - margin)` stays.

## Decision Outcome

- Child stop: `ProcessRunner` stays the one process seam for the children that devops-cli starts. Its sync run stops the whole descendant tree with psutil: SIGTERM, a grace wait, then SIGKILL. A SIGTERM to devops, also during an attempt, stops the trees of its children first. Only `core/process.py` imports psutil. pydantic-ai `LocalWorkspace` keeps its own group SIGKILL for agent commands.
- Locks: filelock, with `is_singleton=True` where one thread takes the lock again.
- Retries: tenacity, built at the call, waits through `clock.sleep` or `clock.sleep_async`, and stops on a deadline with the `core/polling` stops. HTTP retries live in the transports, with one retry layer per call. Code does not hand-write a loop that tenacity can express.
- Sub-tasks: thread pools carry the caller's context. FastMCP and pydantic-ai own their worker threads. Product code starts no event loop inside a running loop.
- Deadlines: model runs use the pydantic-ai run timeout. Polls use `core/polling.py`. External tools wait with their own flags.

### Consequences

- Good, because each concern has one owner, and many custom loops go.
- Good, because tests drive every wait through the clock seam.
- Bad, because psutil is a new runtime dependency.
- Bad, because tenacity and psutil add a few milliseconds of import time on the CLI paths that use them.
- Neutral, because each delivery issue lists its own behavior changes.

### Confirmation

- Ruff `banned-api` (TID251) refuses `psutil` outside `core/process.py`, and `ThreadPoolExecutor` from `concurrent.futures` or `concurrent.futures.thread` outside `telemetry/tracer.py`. Each other use has a `noqa: TID251` with a reason.
- A pre-commit rule refuses a direct `subprocess`, `os.system`, `os.popen` or asyncio subprocess call in `src/` outside `core/process.py`.
- An ast-grep rule refuses `from devops_cli.core.clock import <name>` in `src/`.
- `tests/core/test_process_contract.py` proves the tree stop on real children.
- deptry checks that `src` declares each tool that it imports.

## More Information

The delivery issues carry the API mapping of each mechanism. This record keeps the rules of ADR 0007.

## Status History

- 2026-12-05: Fact out of date: Locks, filelock left the dependencies with the gate slots (#8042); #8516 adds it back for the quota ledger.
