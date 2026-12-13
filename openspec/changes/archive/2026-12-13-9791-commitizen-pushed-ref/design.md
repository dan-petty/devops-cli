# Design

## Decisions

- **The range ends at the pushed commit, else the pushed ref, else `HEAD`.** The entry holds `origin/main..${PRE_COMMIT_TO_REF:-${PRE_COMMIT_LOCAL_BRANCH:-HEAD}}`. pre-commit sets `PRE_COMMIT_TO_REF` for a push into a ref that the remote knows. For the first push of a whole history it sets only `PRE_COMMIT_LOCAL_BRANCH`, the pushed ref. `HEAD` stays the last fallback for a run with no push, such as a manual run.
- **`HEAD` is not the pushed ref.** A push can send any ref from any checkout. With the range `origin/main..HEAD`, a first push of a ref with a bad message passes when `HEAD` is clean. A clean ref fails when `HEAD` holds a bad message, for example the seed push of `refs/remotes/origin/main` from a clone that sits on another branch. Real pushes to empty bare remotes show both cases (Feasibility of the proposal).
- **A push that deletes a ref runs no hook.** `_pre_push_ns` of `pre_commit/commands/hook_impl.py` skips each line whose local object name is all zeros, so the entry never sees a delete and needs no rule for one.
- **The entry prints one line for the exit code 124.** Coreutils `timeout` prints no text when it ends a command. The hook then failed with only its name and the code. The entry keeps the code and prints one line that says the check ran out of time, as the hook `branch-current` does for its fetch. A second push passes when the host is less busy. The test of the line puts a `timeout` stub that exits 124 at once first on `PATH`.
- **The script is the one `args` item of the hook.** `entry: bash -c` and one `args` script give a script with several lines and no quoting of the line breaks, as in `branch-current`. The script still runs `cz` through `uv run --no-sync`, as the other local hooks do.
- **Each comment sits above the hook that it describes.** The comment of the `commitizen` hook describes that hook, and the comment of `commitizen-branch` describes the local hook. A comment copies no limit of another hook. The test `tests/invariants/test_workflow_contracts.py` owns the time budget of the stage `pre-push`, so a number in a comment goes out of date.
- **The limit of 4 s for `ruff-check` is thin over all files.** The hook runs on the files of a push. It runs on all files for the first push of a whole history, in the `manual` stage, in `make lint` and in the CI job `Static Analysis`. The limit comes from #9774, and this change leaves it as it is. On 2026-12-13, the load was 11 to 14 on 16 CPUs. A cold run, with no Ruff cache, over all 2729 Python files took:
  - Unpinned: 0.76 to 0.99 s in 7 runs.
  - Pinned to 2 CPUs: 1.15 to 2.23 s in 5 runs.
  - Pinned to 1 CPU: 2.31 to 2.70 s in 5 runs.
  - The CPU time of a run was 2.1 to 3.4 s.

  A host with one CPU and a load far over its CPU count can take more than 4 s. The hook then fails with the line of `timeout`, and a second run passes. The documents say that the hook runs on all files in these runs.
- **The limit of 6 s for `cz` is thin on a loaded host.** The measure of #9774 was 1.15 to 5.46 s for a range of one commit. The load was 35 to 36 on 16 CPUs. A run that reaches 6 s fails the hook with the new line.
- **The tests run the entry.** `tests/support/commitizen_branch_hook.py` reads the entry and the `args` from `.pre-commit-config.yaml` and runs them with `UV_PROJECT` set to the repository, so that `uv run` finds the environment from a throwaway repository. It sets the two variables as pre-commit sets them. No test asserts a value of the config.

## Rejected alternatives

- **Keep the hook of the commitizen repository and override its `entry`.** `CONFIG_HOOK_DICT` of `pre_commit/clientlib.py` (line 439) lets the hook of a repo set each key of the manifest hook dict except `id`. So `entry: bash -c`, one `args` script and `stages: [pre-push]` replace the upstream `entry` and `args`.
  - Proof of 2026-12-13: the same real pushes give the same results as the local hook. The throwaway repository held the repo at `v4.20.1` and this override.
  - A bad pushed ref fails. A clean pushed ref with a bad `HEAD` passes. The seed push passes. The stub `timeout` gives the exit code 124 with the line.
  - The override works, and the design keeps the local hook for three reasons.
  - The override is not simpler. It removes `name`, `language`, `pass_filenames` and `always_run`. It must still repeat `stages: [pre-push]`, because the invariant reads the stages of the config and not of the manifest.
  - The hook then runs the `cz` of the hook environment of pre-commit, which `rev` pins. The tests and the job `Semantic PR title` run the `cz` of `uv.lock`. Two pins decide the exit codes 3, 14 and 23, and no check keeps them equal.
  - The keys that the entry does not repeat, such as `always_run` and `pass_filenames`, come from the manifest at each change of `rev`.
- **Check `HEAD` when `PRE_COMMIT_TO_REF` is unset.** The check then reads another ref than the push sends. The tests `test_a_first_push_checks_the_pushed_ref_and_not_head` and `test_a_bad_head_does_not_fail_the_first_push_of_a_clean_ref` refuse this.
- **Skip the hook when `PRE_COMMIT_TO_REF` is unset.** Issue #9774 records that every hook runs on every push. A push of a ref with a bad commit would also pass whenever pre-commit sets no range. The test `test_an_unset_range_checks_head_and_does_not_skip_it` refuses this.
- **Pass every failure of `cz check`.** An unknown revision (exit 23) would pass, so a typo in the range would turn the hook off. The test `test_a_failure_of_cz_other_than_no_commit_found_fails` refuses this.
- **Raise the limit of `ruff-check` or `commitizen-branch`.** The limits add up to 94 s. With the 25 s of the rest of a push, that is 1 s under the 120 s of the agent shell (`tests/invariants/test_workflow_contracts.py`). Any rise needs a decision on the time budget, and this change makes none.
