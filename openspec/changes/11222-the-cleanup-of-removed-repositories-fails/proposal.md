# Proposal: #11222

## Why
The cleanup of removed repositories (#11134 closed as completed, released in v0.422.0; PR #11192 closed, merged on 2026-12-23) does not work. It raises `ValidationError` on the Valkey keys of the shared request windows, and it gets the wrong data folder, so it reports a clone as removed while the clone stays. Fault 1 hides fault 2, and the sweep still ends with status 0, so only the error log shows it: Loki holds 133 lines `Absent repository cleanup failed after sweep` of `roadmap-sweep` in the 24 hours before 2026-12-24 08:15 UTC. The gauge `roadmap_absent_repositories` cannot show it. The sweep pod sets it in its own process, Prometheus does not scrape that pod, and #11126 owns the export.

## What Changes
- `_extract_repo_key` in `src/devops_cli/roadmap/sweep.py` returns the `key` of `repo_ref_or_none(parts[3])` (`src/devops_cli/github/repo_ref.py:277`), which is `None` for a segment that `RepoRef` refuses. The cleanup therefore skips each key of the shared request windows and creates no waiting record for it. The `"/" not in candidate` test that the helper covers is deleted.
- `sweep_cmd` in `src/devops_cli/commands/roadmap_jobs.py` gives `_run_absent_repo_cleanup` the parent of `service_state_dir()`, which is the data folder that `repo_clone_path` expects. After the 7-day wait the cleanup deletes `roadmap/<owner>/<name>/clone`.
- The test file `tests/commands/test_roadmap_sweep_clone.py` gains a test that runs `devops roadmap sweep` with the real `cleanup_absent_repositories`, a shared request window key, a waiting record of 8 days and the clone folder of the removed repository.

`devops roadmap sweep` is behavior that a consumer observes: after the change the cleanup completes in a full sweep, deletes the clone and logs no error. So the change carries a spec delta to `roadmap-sweep`. No command option, message or generated document changes, because the help text of the command and its tables stay as they are.

The change fits one pull request.

## Capabilities
- Modified: `roadmap-sweep` (adds two requirements: the cleanup skips a key that names no repository, and the sweep gives the cleanup the data folder of the clone).

## Impact
`cleanup_absent_repositories`, `_extract_repo_key`, `sweep_cmd` and `_run_absent_repo_cleanup`. A removed repository loses its keys and its clone 7 days after the first full sweep that does not name it. No manifest, setting, metric name or dependency changes.

## Feasibility
**Premise verdict:** holds

Both faults are in the tree and were confirmed on the current `main` with `uv run python`:

- Fault 1: `_extract_repo_key("roadmap:v1:limits:LIMITER/abc/all/4000/1/hour")` returns `limiter/abc/all/4000/1/hour` (`src/devops_cli/roadmap/sweep.py:477-487` accepts any `parts[3]` that holds `/`), and `RepoRef` of that value raises `ValidationError`. `cleanup_absent_repositories` calls `RepoRef(repo_key)` at `src/devops_cli/roadmap/sweep.py:599` inside the scan loop, so the raise ends the whole cleanup. The key form is the form of the limiter library: `limits` `RedisStorage.prefixed_key` returns `f"{prefix}:{key}"` with the prefix `WINDOW_KEY_PREFIX` (`src/devops_cli/roadmap/shared_state.py:70-71,236-241`) and `RateLimitItemPerHour(4000).key_for("all", "abc")` returns `LIMITER/all/abc/4000/1/hour`.
- Fault 2: `repo_clone_path(Path("/tmp/d"), "Example/Gone")` returns `/tmp/d/roadmap/example/gone/clone`, while `repo_clone_path(service_state_dir(Path("/tmp/d")), "Example/Gone")` returns `/tmp/d/roadmap/roadmap/example/gone/clone`. `sweep_cmd` passes `service_state_dir()` (`src/devops_cli/commands/roadmap_jobs.py:1576`), which `src/devops_cli/roadmap/run.py:1821-1824` defines as `<data dir>/roadmap`. `service_state_dir(...).parent` is `/tmp/d`.
- Census of the keys under `roadmap:v1:*` that the scan can reach, from `grep -rhoE '"roadmap:v1:[a-z-]+' src --include=*.py | sort -u` and `grep -rn "service_key(" src --include=*.py`: 8 kinds built with `service_key` (`brain-limits`, `brain-rev`, `delivery`, `halt`, `hold`, `limits`, `runs`, `sentinel`) and the scope kinds of `src/devops_cli/roadmap/brain_store.py:219` and the literals `absent`, `brain-`, `brain-deny`, `brain-entries`, `brain-jobdigest`, `brain-pending`, `brain-pending-`, `delivery`, `sentinel`. One kind puts a value that holds a `/` and names no repository in `parts[3]`: `limits`, which the limiter library forms as `LIMITER/<id>/all/4000/1/hour`. The library also forms the keys of `brain-limits` (`src/devops_cli/roadmap/brain_store.py:577`), but their `parts[3]` is `ws` or `job`, and `parts[3]` of the index `runs` (`src/devops_cli/roadmap/run_record.py:87`) is `all`, so these give `None` before and after the change. The count of live keys in `valkey-roadmap` is unverified here, because this plan runs offline; the guard covers every key under the prefix, so the count does not change the fix. Keys of the other kinds that hold no `/` already give `None` at `src/devops_cli/roadmap/sweep.py:485`.
- The waiting records need no guard. `_load_waiting_records` (`src/devops_cli/roadmap/sweep.py:490-506`) reads only records that `cleanup_absent_repositories` writes from `ref.key` of a `RepoRef` (`src/devops_cli/roadmap/sweep.py:600-604`), so each `repo` value in a record is a repository name.

## Existing Tool Considered
The alternatives check in the issue body records verdict `none` and no tool. No open tool or library covers this bug fix: the two faults are in our own code, `_extract_repo_key` and the argument of `_run_absent_repo_cleanup`. The written cost to fix and keep the fix: about 2,000 tokens and 1 hour of work. The rate limiter library `limits` already owns the key form, so the change deletes no adapter.

The change deletes the `"/" not in candidate` test in `_extract_repo_key` (`src/devops_cli/roadmap/sweep.py:485`), which `RepoRef` covers, and no other internal code.
