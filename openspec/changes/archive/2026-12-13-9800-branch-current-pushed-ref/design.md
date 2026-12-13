# Design

## Decisions

- **The hook tests the pushed commit, else the pushed ref, else `HEAD`.** The entry holds `"${PRE_COMMIT_TO_REF:-${PRE_COMMIT_LOCAL_BRANCH:-HEAD}}"`. pre-commit sets `PRE_COMMIT_TO_REF` for a push into a ref that the remote knows. For the first push of a whole history it sets only `PRE_COMMIT_LOCAL_BRANCH`. `HEAD` stays the last rung for a run with no push, such as a manual run.
- **The rule is the rule of `commitizen-branch`.** Both hooks read the same push, so both use the same three rungs. The two comments of `.pre-commit-config.yaml` say it in the same words.
- **A push that deletes a ref runs no hook.** `_pre_push_ns` of `pre_commit/commands/hook_impl.py` skips each line whose local object name is all zeros, so the entry needs no rule for a delete. A push that adds no commit ended with `Everything up-to-date` and ran no hook in the real pushes of the proof.
- **The fetch, its two lines and its limit stay.** The change does not touch the 24 s limit. The test `tests/invariants/test_workflow_contracts.py` owns the time budget of the stage `pre-push`, and it passes with no edit.
- **The tests run the entry.** `tests/support/branch_current_hook.py` reads the entry from `.pre-commit-config.yaml`. It sets `PRE_COMMIT_TO_REF` to the hash of a named revision and `PRE_COMMIT_LOCAL_BRANCH` to a ref, or leaves each unset. The default is the old call: the pushed commit is `HEAD`, and no pushed ref is set. No test asserts a value of the config.

## Rejected alternatives

- **Test `HEAD` when `PRE_COMMIT_TO_REF` is unset (the entry of `origin/main`).** The hook then tests another ref than the push sends. A real first push of `stale` from a `HEAD` that holds `origin/main` passes, and `stale` reaches the remote. The tests `test_a_first_push_refuses_a_pushed_ref_that_is_behind_main_when_head_is_current` and `test_a_first_push_passes_a_pushed_ref_that_holds_main_when_head_is_behind` refuse this.
- **Read the pushed ref from the lines that git sends to the hook on stdin.** pre-commit reads those lines itself and gives the hook only the variables, so the entry would read a stream that it does not own. `PRE_COMMIT_LOCAL_BRANCH` holds the same ref (`pre_commit/commands/run.py`, line 402).
