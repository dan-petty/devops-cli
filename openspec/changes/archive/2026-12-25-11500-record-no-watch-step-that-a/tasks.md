# Tasks

## 1. Behavior: roll back a watch step that a stop interrupted

- [x] 1.1 In `tests/roadmap/test_roadmap_sweep_sigterm.py`, add the imports and shared helpers for the watch tests: a GraphQL pull request node and route helper (as in `tests/roadmap/test_roadmap_watch_row.py:96-177`), a route for `compare/main...<head>` with no changed files, the pre-merge path, tasks text and comment body helper (as in `:3065-3110`), a helper that writes one prior `WatchLedgerEntry` to `watch.json`, and a module fixture mark with `keyring_store` and `cluster`. Add `test_a_watch_round_stopped_in_mark_draft_restores_the_ledger_entry`: seed an open item, a ready bot pull request with a failed required check closing that item, and a prior ledger entry; answer `POST /graphql` with the node and route the compare with no files; monkeypatch `devops_cli.roadmap.steps.ready._check_head` to raise `AttemptKilled` on its first call and return `None` on its second call, and answer `gh pr ready` with empty stdout and return code 0 through the process fake. Assert that the first `watch_round` raises `AttemptKilled` and `WatchLedger.read(ledger_path).pulls[pull]` equals the prior entry, then assert that a second round calls the patched head check again and reports `pull` in `result.marked_draft`.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_sweep_sigterm.py -k mark_draft` (fails before task 1.4)
- [x] 1.2 In `tests/roadmap/test_roadmap_sweep_sigterm.py`, add `test_a_watch_round_stopped_in_the_pre_merge_comment_restores_the_ledger_entry`: seed an open item, a green delivery pull request closing it, and a prior ledger entry whose `pre_merge_head` is not the current head; answer `POST /graphql`, route the compare and `tasks.md` reads for a change with an unfinished step before the merge, and route `POST /repos/{REPO}/issues/{pull}/comments`. Monkeypatch `devops_cli.roadmap.watch_row.post_client_job_comment` to raise `AttemptKilled` on its first call and call the real function after that. Assert that the first `watch_round` raises `AttemptKilled` and the ledger keeps the prior entry, and that the second round posts one hold comment and reports `pull` in `result.held_pre_merge`.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_sweep_sigterm.py -k pre_merge` (fails before task 1.4)
- [x] 1.3 In `tests/roadmap/test_roadmap_sweep_sigterm.py`, add `test_a_watch_round_restores_the_ledger_entry_on_a_devopscli_error`: seed an open item, a green delivery pull request closing it, and a prior ledger entry; answer `POST /graphql`, route the compare with no files, and monkeypatch `devops_cli.roadmap.watch_row._apply_due_steps` to raise `DevOpsCLIError`. Assert that `watch_round` raises `DevOpsCLIError` and the ledger keeps the prior entry.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_sweep_sigterm.py -k devopscli_error` (passes before and after the change)
- [x] 1.4 In `src/devops_cli/roadmap/watch_row.py`, change the `except DevOpsCLIError:` clause of `_evaluate_pull` at `:699` to `except BaseException:`, keep the restore of `previous_entry` or the removal of the key when it is absent, and keep the bare `raise`.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_sweep_sigterm.py`

## 2. Checks: confirm the changed files and the change delta

- [x] 2.1 Run the linter on the changed Python files and confirm it reports no finding.
  - Verification: `$ uv run ruff check src/devops_cli/roadmap/watch_row.py tests/roadmap/test_roadmap_sweep_sigterm.py`
- [x] 2.2 Validate the change with strict validation and confirm it passes with no finding.
  - Verification: `$ openspec validate 11500-record-no-watch-step-that-a --strict`

## Workflow follow-up

- Archive the change after every task is ticked: `uv run devops openspec archive 11500-record-no-watch-step-that-a`.
- Pending an agent: run `uv run pytest -n 4 tests/roadmap/test_roadmap_sweep_sigterm.py` and post in one comment on #11500 the result of the interrupted watch round tests; the tests shall pass.
- Pending a person: review the diff in tuicr (`tuicr -r origin/main..HEAD`).
