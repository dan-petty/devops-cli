# Proposal

## Why

`devops roadmap brain daily` ends with exit code 1 when the cache store (`valkey.url`) refuses the connection, and the WorkflowTemplate `roadmap-brain` tries a run again only on exit code 75. One short outage at 20:45 UTC then loses the daily brain run until the next day, and the run counts no `tempfail`, so the alert `BrainTaskFailing` does not see it. The cause is one import class: `src/devops_cli/commands/roadmap_brain.py:12` imports `valkey.exceptions.ValkeyError`, but `open_brain_tiers()` raises `devops_cli.exceptions.valkey.ValkeyConnectionError`, which `_valkey_failures` in `src/devops_cli/valkey/client.py:115` builds, and that class is no subclass of the library class. Five more modules import the same library class (#12048).

## What Changes

- `src/devops_cli/commands/roadmap_brain.py` catches `devops_cli.exceptions.valkey.ValkeyError` at the two handlers that guard `open_brain_tiers()` (lines 79 and 215). A cache store that refuses the connection or gives no answer then ends `devops roadmap brain daily --all-scopes --confirm` and `devops roadmap brain repair --confirm` with exit code 75, prints the message `Valkey unavailable for brain <task>: <error>`, and adds 1 to `devops_cli_brain_task_runs_total{result="tempfail"}`.
- The five modules that the issue lists catch the project class instead of the library class: `src/devops_cli/roadmap/brain_audit.py`, `src/devops_cli/roadmap/brain_jobdigest.py`, `src/devops_cli/roadmap/brain_upkeep.py`, `src/devops_cli/roadmap/consolidate.py` and `src/devops_cli/roadmap/phases/brain.py`. In `brain_audit.py` the class is also the one that `scan_keys` raises, which the handlers of `brain_upkeep.py` catch.
- The tests that made these guarded calls fail with a library error raise the project error instead, so they show the class that `ValkeyClient` raises. New tests assert exit 75 and the `tempfail` count for `daily` and `repair`.

This carries a spec delta because the exit code, the error message and the metric of a devops command are observable.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `project-brain/upkeep`: three added requirements: a brain run ends with exit 75 when the cache store refuses the connection or gives no answer, such a run counts one `tempfail`, and each Valkey handler of the six modules catches `devops_cli.exceptions.valkey.ValkeyError`.

## Impact

Affected code: `src/devops_cli/commands/roadmap_brain.py`, `src/devops_cli/roadmap/brain_audit.py`, `src/devops_cli/roadmap/brain_jobdigest.py`, `src/devops_cli/roadmap/brain_upkeep.py`, `src/devops_cli/roadmap/consolidate.py`, `src/devops_cli/roadmap/phases/brain.py`. Affected tests: `tests/commands/test_roadmap_brain.py`, `tests/roadmap/test_brain_jobdigest.py`, `tests/roadmap/test_brain_upkeep_helpers.py`, `tests/roadmap/test_roadmap_brain_daily.py`, `tests/roadmap/test_roadmap_consolidate.py`. No command, option, help text or manifest changes, so `devops docs generate` writes no change. No new dependency. The change fits one pull request.

## Feasibility

**Premise verdict:** holds

The premise is confirmed against the library and the source of the checkout:

- `valkey 6.2.0`: the probe `python3 -c "from valkey.exceptions import ValkeyError as L; from devops_cli.exceptions.valkey import ValkeyError as P; print(set(P.__mro__) & set(L.__mro__) - {Exception, BaseException, object})"` prints `set()`, and `issubclass(devops_cli.exceptions.valkey.ValkeyConnectionError, valkey.exceptions.ValkeyError)` is `False`. The two classes share no base below `Exception`, so `except ValkeyError` (the library class) at `src/devops_cli/commands/roadmap_brain.py:79` and `:215` never runs for a cache store that is down.
- The guarded call raises the project class: `open_brain_tiers` (`src/devops_cli/roadmap/brain_upkeep.py:78`) calls `assert_tier_reachable` (`src/devops_cli/roadmap/brain_audit.py:171`), which calls `tier.client.execute("PING")`; `ValkeyClient.execute` (`src/devops_cli/valkey/client.py:258`) runs inside `_valkey_failures` (`src/devops_cli/valkey/client.py:90`), which raises `ValkeyConnectionError` at line 115 for a refused connection and `ValkeyTimeoutError` at line 109 for no answer.
- Census of the set that the issue names, `grep -rn "ValkeyError" src/devops_cli/roadmap/brain_audit.py src/devops_cli/roadmap/brain_jobdigest.py src/devops_cli/roadmap/brain_upkeep.py src/devops_cli/roadmap/consolidate.py src/devops_cli/roadmap/phases/brain.py`: 5 library import lines (14, 22, 20, 43, 35), 9 `except ValkeyError` lines (brain_jobdigest 75 and 97, brain_upkeep 310, 541, 678, 752, 862, consolidate 376 and 405), 3 handlers that name the class in a tuple with `BrainStoreError` (brain_upkeep 553, 690, 806), 1 `raise ValkeyError` (brain_audit 194) and 1 tuple `_STORE_ERRORS` (phases/brain 79). Each member is decided as changed to the project class, because each guarded call goes through `ValkeyClient` or a tier over it; no member is removed or allowlisted.
- The same census over the whole tree, `grep -rn "from valkey.exceptions import ValkeyError" src/`, gives 6 lines: the five modules and `src/devops_cli/commands/roadmap_brain.py:12`. The other roadmap modules already import the project class, for example `src/devops_cli/roadmap/brain_store.py:64`.

## Existing Tool Considered

The alternatives check of 2026-12-28 gives verdict `none` and names no tool. No open tool or library supplies the catch of the project's `ValkeyError` family in the project's own handlers: the mapping from `valkey-py` errors to `devops_cli.exceptions.valkey` already exists in `src/devops_cli/valkey/client.py:90`, and the missing part is the class in six `import` lines. The change deletes no internal code and adds none: it corrects the exception class in the existing handlers. Cost to build: about 3,000 tokens and 30 minutes of agent time, and no new code to keep or fix.
