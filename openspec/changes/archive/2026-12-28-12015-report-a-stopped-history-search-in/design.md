# Design

## Context

See `proposal.md` - Why. `_Run.newest_commit` (`src/devops_cli/roadmap/stage/stage_probe.py:202-206`) runs `git log -n1 --format=%h %as %s` through `_Run.git` (`:138-146`), which calls `git_result` (`src/devops_cli/roadmap/refine/refine.py:1122-1137`). `git_result` returns the code 124 and the text `git command timed out after 15 seconds` when the 15 s limit stops the command (`refine.py:1119`, `:1135-1137`), and the code of git when git itself fails. `newest_commit` folds every code other than 0 into `""` (`stage_probe.py:206`), and its two callers test the result with `if commit`: `_removal` (`:301-309`) and `identifier` (`:335-340`). `grep -rn newest_commit src/ tests/` finds no other caller of the probe method.

The tests of the probe run against a real git repository (`stage_repo` of `tests/roadmap/stage/test_roadmap_stage_probe.py:39-50`) and already replace `stage_probe.git_result` with a double in `test_every_command_reads_and_the_checkout_does_not_change` (`:224-238`). A doubled `git_result` gives a probe run the result `(124, "git command timed out after 15 seconds")` for one command and the real result for the others, with no cluster and no wait.

## Goals / Non-Goals

**Goals:**

- Give the model a line that says that the history search did not finish, and that makes no statement on the history.
- Keep the two current texts for a completed search that exits with code 0 and finds no commit.

**Non-Goals:**

- Change the timeout, the number of commands of the budget, or the git commands that the probe runs.
- Retry a stopped command, or raise an exception from the probe.
- Change the definition lookup of `definition_lines` or the path lookup of `git cat-file`.

## Decisions

### D1: `newest_commit` returns `None` for a failed command and `""` for a search with no commit

`git_result` returns three kinds of result: a commit text with code 0, an empty text with code 0, and an error text with a code other than 0 (`src/devops_cli/roadmap/refine/refine.py:1130-1137`). An empty text with code 0 means the history holds no such commit, and a code other than 0 means the command did not decide. `_Run.newest_commit` therefore returns `None` when `code != 0` and `out.strip()` when `code == 0`, and its return type becomes `str | None`. A completed search with no commit keeps the value `""` that it has today, so a caller that tests `if commit` still reads it as no commit only after it has checked for `None`.

An exception was rejected (see below) because the probe writes one line for each cited item and continues with the other items after one failed command (`src/devops_cli/roadmap/stage/stage_probe.py:409-417`).

### D2: Two new message keys, and the two current keys keep their text

Add `stage_probe_name_search_failed` and `stage_probe_path_search_failed` to `MESSAGES.roadmap` in `src/devops_cli/lang/en/messages.py`, beside `stage_probe_name_never` (`:4733`) and `stage_probe_path_never` (`:4724`). They take no argument, because the caller already names the item in the sentence that holds them:

- `stage_probe_name_search_failed = "The history search for its text did not finish, so this says nothing about the history."`
- `stage_probe_path_search_failed = "The history search for it did not finish, so this says nothing about the history."`

`stage_probe_name_never` and `stage_probe_path_never` keep their current text, because the issue asks for the two texts of today when the command exits with code 0 and finds no commit.

### D3: One helper on `_Run` picks the sentence of the three results

Add `_history_sentence(self, commit: str | None, *, touched: str, never: str, failed: str) -> str` to `_Run` in `src/devops_cli/roadmap/stage/stage_probe.py`. It returns `failed` for `None`, `touched.format(commit=commit)` for a non-empty commit, and `never` for `""`. `_Run._removal` passes `touched=texts.stage_probe_removed`, `never=texts.stage_probe_path_never` and `failed=texts.stage_probe_path_search_failed`. `_Run.identifier` passes `touched=texts.stage_probe_touched`, `never=texts.stage_probe_name_never` and `failed=texts.stage_probe_name_search_failed`. The helper takes the message templates and not the keys, so mypy checks the attributes and no caller can name a key that the catalog lacks.

The path probe `_Run.path` (`stage_probe.py:288`, `:298`) and the identifier probe (`:335`) keep their branch on the command budget, which gives an empty `removal` text when no command is left. That branch does not change.

## Rejected alternatives

- **Keep `""` for both results and return a second flag.** The two callers, `_Run._removal` (`src/devops_cli/roadmap/stage/stage_probe.py:304`) and `_Run.identifier` (`:335`), must pass the flag into the sentence they write, and a caller that drops it gives the false statement again. One return value with three states forces each caller to decide.
- **Raise an exception on a code other than 0.** `probe_premise` calls `run.path_or_field` and `run.identifier` in a loop over the cited items (`src/devops_cli/roadmap/stage/stage_probe.py:409-417`) with no `try`. An exception from `newest_commit` ends the whole probe, so the model loses the lines of the items after the first failed command.
- **Give `stage_probe_name_never` and `stage_probe_path_never` a new text for the failed command.** The issue requires the two texts of today for a search that exits with code 0 and finds no commit. One key cannot hold both texts.
- **Write the failure sentence as a literal string in `stage_probe.py`.** Every line of the probe reads its text from `MESSAGES.roadmap`: `texts = MESSAGES.roadmap` in `_Run.path` (`stage_probe.py:279`), `_Run._removal` (`:301`) and `_Run.identifier` (`:312`). A literal breaks that pattern.
- **Duplicate the three-way branch in `_removal` and `identifier`.** Two copies can drift, and a later caller of `newest_commit` must repeat the branch a third time.

## Risks / Trade-offs

- A probe run that reaches the time limit now writes a line that says less than the line of today: the model learns that the history was not searched and must decide without it. This is the fact, though, and the line says what happened.
- The probe gains one `str | None` return. Both callers read it in one helper (D3), so mypy finds a new caller that skips the `None` test only when it formats the value as a text.
- The tests double `stage_probe.git_result` for one command only and delegate the others to the real `git_result` (`tests/roadmap/stage/test_roadmap_stage_probe.py:229-233`), so the tests keep the mark `pytest.mark.live("git")` that the file already holds.

## Open Questions

None.
