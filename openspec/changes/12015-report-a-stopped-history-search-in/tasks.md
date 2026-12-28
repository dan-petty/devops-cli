# Tasks

## 1. Tell a stopped history search from a search with no result

Kind: behavior. Reads: `src/devops_cli/roadmap/stage/stage_probe.py`, `src/devops_cli/roadmap/refine/refine.py`, `src/devops_cli/lang/en/messages.py`, `tests/roadmap/stage/test_roadmap_stage_probe.py`. Changes: `tests/roadmap/stage/test_roadmap_stage_probe.py`, `src/devops_cli/lang/en/messages.py`, `src/devops_cli/roadmap/stage/stage_probe.py`.

- [ ] 1.1 Write the failing tests first in `tests/roadmap/stage/test_roadmap_stage_probe.py`, beside `test_an_identifier_that_no_commit_held_says_so`. Add a helper that replaces `stage_probe.git_result` with a double which returns a given `(code, out)` pair when the first argument is `log` and calls the real `git_result` for every other command, as `test_every_command_reads_and_the_checkout_does_not_change` does. Import `MESSAGES` from `devops_cli.lang` and `_Run` from `devops_cli.roadmap.stage.stage_probe`. Add these tests: (a) the body `Call \`brand_new_function\`.` with the pair `(124, "git command timed out after 15 seconds")`: the probe text holds `MESSAGES.roadmap.stage_probe_name_search_failed` and holds no `MESSAGES.roadmap.stage_probe_name_never`; (b) the same body with `(1, "fatal: bad revision")`: the same two assertions; (c) the body `Add \`src/devops_cli/never.py\`.` with `(124, "git command timed out after 15 seconds")`: the probe text holds `MESSAGES.roadmap.stage_probe_path_search_failed` and holds no `MESSAGES.roadmap.stage_probe_path_never`; (d) the body `` `brand_new_function` `` and `` `src/devops_cli/never.py` `` with `(0, "")`: the probe text holds `MESSAGES.roadmap.stage_probe_path_never` and `MESSAGES.roadmap.stage_probe_name_never`, and holds neither of the two failed texts; (e) a direct call of `_Run(repo.clone, sha).newest_commit("-Sx", sha, "--", "src/")` with the `_Run.git` attribute replaced by a double returning `(1, "fatal: bad revision")` returns `None`, and the same call with a double returning `(0, "")` returns `""`. On the base, tests (a), (b) and (c) fail with the "never" text.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/stage/test_roadmap_stage_probe.py` (fails before 1.2, passes after)
- [ ] 1.2 Add the two message keys `stage_probe_name_search_failed` and `stage_probe_path_search_failed` to `MESSAGES.roadmap` in `src/devops_cli/lang/en/messages.py`, after `stage_probe_name_never`; their text is in design D2. Keep the text of `stage_probe_name_never` and `stage_probe_path_never`. In `src/devops_cli/roadmap/stage/stage_probe.py`, make `_Run.newest_commit` return `str | None`: `None` when `code != 0` and `out.strip()` when `code == 0`, and update its docstring. Add `_Run._history_sentence` as design D3 gives it, and call it from `_Run._removal` and `_Run.identifier` in place of their `if commit` branch. Change no other command or branch of the probe.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/stage/test_roadmap_stage_probe.py`
  - Verification: `$ uv run ruff check src/devops_cli/roadmap/stage/stage_probe.py src/devops_cli/lang/en/messages.py tests/roadmap/stage/test_roadmap_stage_probe.py`
  - Verification: `$ uv run mypy src/devops_cli/roadmap/stage/stage_probe.py`

## 2. Regenerate the generated documents

Kind: documents. Reads: `docs/CLI_REFERENCE.md`. Changes: the generated documents that `devops docs generate` writes.

- [ ] 2.1 Run `devops docs generate` after task 1.2, and commit the documents that it writes, if any. The group touches `src/devops_cli/lang/`; the new message keys are not part of a generated document, so the command is expected to write none.
  - Verification: `$ uv run devops docs check`

## 3. State the stopped search in the stage document

Kind: documents. Reads: `docs/roadmap/stage.md`. Changes: `docs/roadmap/stage.md`.

- [ ] 3.1 Add one sentence to the paragraph "The premise probe asks the staging commit..." of `docs/roadmap/stage.md`, in ASD-STE100: "When the history search of a missing path or identifier ends with a code other than 0, the line says that the search did not finish, and the line makes no statement on the history."
  - Verification: `$ uv run devops docs check`
  - Verification: `$ uv run pre-commit run rumdl-check --files docs/roadmap/stage.md`

## Workflow follow-up

- Archive the change with `uv run devops openspec archive 12015-report-a-stopped-history-search-in` after every task is ticked and the checks pass, so the delta writes the requirements into `openspec/specs/roadmap-stage/premise/spec.md`.
- Pending an agent: after the pull request merges, run `uv run pytest -n 4 tests/roadmap/stage/test_roadmap_stage_probe.py` and `uv run pre-commit run openspec-validate --all-files`, and post in one comment on #12015 that the tests pass, the hook exits 0, and `openspec/specs/roadmap-stage/premise/spec.md` names the line that says a history search did not finish.
- Pending a person: review the diff in tuicr (`tuicr -r origin/main..HEAD`).
