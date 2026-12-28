# Proposal

## Why

The premise probe of the stage job gives the plan model a false statement when its `git log` history search reaches the 15 s limit. `_Run.newest_commit` reads the code of `git_result` and turns each code other than 0 into an empty text (`src/devops_cli/roadmap/stage/stage_probe.py:205-206`), and `git_result` returns the code 124 with the text `git command timed out after 15 seconds` when the limit stops the command (`src/devops_cli/roadmap/refine/refine.py:1135-1137`). `_Run.identifier` and `_Run._removal` read that empty text as "no commit", so the probe line says "No commit in the history added or removed its text." (`src/devops_cli/lang/en/messages.py:4733`) when the history was never searched (#12015).

## What Changes

- `_Run.newest_commit` in `src/devops_cli/roadmap/stage/stage_probe.py` returns `None` when the `git log` command exits with a code other than 0, and keeps the empty text when the command exits with code 0 and finds no commit.
- One helper on `_Run`, `_history_sentence`, picks the sentence of the three results of a history search: a commit, no commit, and a stopped search. `_Run._removal` and `_Run.identifier` call it, so the two probes cannot read the same result in two ways.
- Two new texts in `src/devops_cli/lang/en/messages.py`, `stage_probe_name_search_failed` and `stage_probe_path_search_failed`. They say that the history search did not finish and make no statement on the history. `stage_probe_name_never` and `stage_probe_path_never` keep their current text and stay the answer of a completed search with no commit.
- Offline tests in `tests/roadmap/stage/test_roadmap_stage_probe.py` double `stage_probe.git_result` with the result of a timed-out command `(124, "git command timed out after 15 seconds")` and with the result of a completed search `(0, "")`, and call `_Run.newest_commit` directly.
- One sentence in `docs/roadmap/stage.md` says that a history search that ends with a code other than 0 gives a line that says so.
- The change alters the text of a probe line that the plan model reads, so it carries a spec delta.
- Fits one pull request.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `roadmap-stage/premise`: the probe names a history search that did not finish, and keeps the two current texts for a completed search that finds no commit.

## Impact

- Changed source: `src/devops_cli/roadmap/stage/stage_probe.py`, `src/devops_cli/lang/en/messages.py`.
- Tests: `tests/roadmap/stage/test_roadmap_stage_probe.py`.
- Documents: `docs/roadmap/stage.md`.
- Spec delta: `openspec/changes/12015-report-a-stopped-history-search-in/specs/roadmap-stage/premise/spec.md`; the archive updates `openspec/specs/roadmap-stage/premise/spec.md`.
- `_Run.newest_commit` has two call sites, `_Run._removal` (`stage_probe.py:304`) and `_Run.identifier` (`stage_probe.py:335`), and `grep -rn newest_commit src/` finds no other caller.
- No new package, setting, command, manifest or network egress. No git command is added: the probe runs the same commands as before.

## Feasibility

**Premise verdict:** holds

- `_Run.newest_commit` returns `out.strip() if code == 0 else ""` (`src/devops_cli/roadmap/stage/stage_probe.py:205-206`), and `_Run._removal` (`:304-309`) and `_Run.identifier` (`:335-340`) test the result with `if commit`, so a failed command and a search with no result give the same text.
- `git_result` returns `124, f"git command timed out after {exc.timeout} seconds"` on `subprocess.TimeoutExpired` (`src/devops_cli/roadmap/refine/refine.py:1121-1137`), and the default timeout is 15 s (`refine.py:1119`), which matches the log line of the issue: `subprocess.git subcommand=log args=39 status=timeout duration=15.03 s`.
- A plan-run probe with Python 3.15.3 through `uv run --no-sync python`, with `_Run.git` replaced by a double, printed `newest_commit(124) = ''` and `newest_commit(0,"") = ''`: the two results are the same today.
- `uv run --no-sync pytest -n 4 tests/roadmap/stage/test_roadmap_stage_probe.py` passed 27 tests on the plan base, among them `test_a_path_that_no_commit_held_says_so` and `test_an_identifier_that_no_commit_held_says_so`, which show that git exits with code 0 and no output for a path and a name that no commit held.
- Fits one pull request.

## Existing Tool Considered

The alternatives check of 2026-12-28 in the #12015 body records `none`: its searches found no library that reads git exit codes for the probe. This change builds one return value and two message texts in the code the probe already holds. Cost: about 1,000 tokens to write the two message texts, one helper and the tests, about 500 tokens to keep and fix them, and under one hour of elapsed time. Internal code deleted: none.
