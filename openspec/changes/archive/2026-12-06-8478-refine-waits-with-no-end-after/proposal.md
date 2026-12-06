# Proposal: #8478

## Why

Refine stops with no end on an item whose refine section changed after its last round (#8478).
`check_person_edits` (`src/devops_cli/roadmap/refine/refine.py:4089`) compares the hash of the section with `refine.section_hash`.
When the two differ, `_Selection.consider` (`src/devops_cli/roadmap/refine/refine.py:3832`) puts the item on the wait `edit` and sends no model request, and `refine_one_item` (`src/devops_cli/roadmap/refine/refine.py:4634`) stops the same way, so `--item` does not help.
No act of a person ends that wait: `is_unchanged` (`src/devops_cli/roadmap/body_hash.py:451-457`) compares the text outside the section and the section, so the item never reaches the wait check (`src/devops_cli/roadmap/refine/refine.py:3813`), and a reply or an edit of the text above the section leaves the section hash as it was.
The issue's scan of 2026-12-04 found 21 open New and Blocked items in that state, and the owner and an agent edit item bodies through the owner account, so an ordinary correction of a fact starts the wait.

## What Changes

- A refine section that does not hash as `refine.section_hash` is input for the next round.
  The round reads the section with the body, plans the item again, writes a new section and records the hash of that section.
  `check_person_edits` and its two calls go, so a changed section is no wait in the selection, in the round of one item and under `--item`.
  A body that holds a section and a record with no `refine.section_hash` is input too.
- The check before a write covers the section as well as the text outside it.
  `_outside_unchanged_since_read` (`src/devops_cli/roadmap/refine/refine.py:5443`) compares only the text outside the section today, so a section that a person edits during a round is lost.
  The round compares the whole body that it read, and a round that finds another body writes nothing and leaves the item to the next round.
  The record-only check `_body_unchanged_since_read` stays.
- `devops roadmap explain` reports such an item as taken by refine, because the wait is gone.
  It names no wait that a reply or a body edit cannot end: the texts that name those acts are `refine_left_person_hint` (`src/devops_cli/lang/en/messages.py:3065`) and `inbox_clears["refine"]` (`src/devops_cli/lang/en/messages.py:4526`), and each stays with the waits that those acts end.
- `devops roadmap inbox` lists no refine line for an open New item whose refine section does not hash as `refine.section_hash`.
  `refine_wait_on_person` (`src/devops_cli/roadmap/inbox.py:255`) reads the job record only, so it lists such an item as a wait on a person while the next round takes it.
- `docs/roadmap/refine.md` states what a changed section does.
  `docs/roadmap/repair.md:25`, `docs/roadmap/inbox.md` and the docstring of `src/devops_cli/roadmap/repair.py:17-18` agree with it: a section that refine has not read is input for the next round, and the repair pass leaves that item because its write removes the section.
- No **BREAKING** change. No setting, record key, command, option, message, prompt or dependency changes.

This change carries a spec delta because the selection of `devops roadmap refine`, the reason of `devops roadmap explain` and the lines of `devops roadmap inbox` are behavior that a consumer observes.

The change fits one pull request.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `roadmap-refine/selection`: a new requirement "A changed refine section is input for the next round" states that a section that does not hash as `refine.section_hash` gives a round instead of a wait.
- `roadmap-refine/writes`: the requirement "A refine round skips an item that changed since the read" covers a change of the refine section, and it gains the scenario of a section that changes during a round.
- `roadmap-inbox`: the requirement "The inbox lists each New item that waits on a person in refine" leaves out an item whose refine section does not hash as `refine.section_hash`.
- `roadmap-explain`: the requirement "The command names the first rule that stops each job" gains the scenario of an item whose refine section changed.
- `roadmap-repair`: the requirement "The pass leaves an Item that a person set" states that the pass leaves an item whose refine section does not hash as `refine.section_hash`, and why.

## Impact

- `src/devops_cli/roadmap/refine/refine.py`: `check_person_edits` and its two calls go, the name leaves `__all__`, the module docstring and the docstring of `consider` state the new rule, `RefinedItem.read_hash` becomes `read_body_hash` (the hash of the whole body that the round read), and `_outside_unchanged_since_read` becomes the guard of the whole body.
- `src/devops_cli/roadmap/inbox.py`: `refine_wait_on_person` compares the section of the body of the listing with `refine.section_hash`.
- `src/devops_cli/roadmap/repair.py`: the module docstring states why the pass leaves an item whose section refine has not read. No code changes.
- Tests: `tests/roadmap/refine/test_roadmap_refine_selection.py` loses 3 tests and gains 2, `tests/roadmap/refine/test_roadmap_refine_round.py` gains 1, `tests/roadmap/test_roadmap_inbox.py` gains 1, and `tests/roadmap/test_roadmap_explain.py` gains 1.
- Documents: `docs/roadmap/refine.md`, `docs/roadmap/repair.md` and `docs/roadmap/inbox.md`.
- No `src/devops_cli/lang/` text, no generated command page and no `devops docs generate` run: the command help keeps its text.
- After the release, the next round of the Service takes the 21 items of the issue's list, which is one model call each.
  The count is unverified: the read-only snapshot cuts each body at 1500 characters (`/run/roadmap/work/github/issues/6592.json`), and a cut body holds no record block, so no tool of this run can compare a section with its recorded hash.
  The census is the post-merge check of the plan (`Pending an agent`, `uv run devops roadmap explain <number>` on each item), which decides each of the 21: an item that the round takes leaves the wait, an item that another wait holds stays under that wait, and an item that closed is out of the census.
- The dependency #8185 is closed: its rules are in the tree (`docs/roadmap/refine.md:34` and `:149`, `src/devops_cli/roadmap/refine/refine.py:3246` and `:3540`), so this pull request opens on top of it and changes the same files without a conflict.
- Until the release reaches the cluster, an agent ends the wait of one item by moving each corrected fact above the section and writing the body without the section, as `devops roadmap repair` does for a stub block (`src/devops_cli/roadmap/repair.py:8-11`).

## Feasibility

- `git grep -n "check_person_edits" -- src/ tests/` prints 8 lines: the module docstring at `src/devops_cli/roadmap/refine/refine.py:16`, the call in the selection at line 3832, the definition at line 4089, the call in the round of one item at line 4634, the name in `__all__` at line 6191, and 3 lines of `tests/roadmap/refine/test_roadmap_refine_selection.py` (lines 30, 243 and 249).
- `src/devops_cli/roadmap/refine/refine.py:4089-4098` `check_person_edits` gives 2 texts: "the body holds a section refine has no record of" for a section with no recorded hash, and "the section's hash differs from the one refine last recorded". Both become input.
- `src/devops_cli/roadmap/body_hash.py:451-457` `is_unchanged` compares `body_hashes(body)` with `(refine.body_hash, refine.section_hash)`, so a changed section makes `is_unchanged` false. `src/devops_cli/roadmap/refine/refine.py:3813-3831` reads the wait only when `is_unchanged` holds, so the changed item never reaches the wait of its record, and the wait cannot end. This is the cause that the issue names.
- A probe of this run changes one word between the markers of a body and compares the two hashes of `body_hash`: the hash outside the section is the same and the hash of the section differs, which prints `outside same: True` and `section same: False`.
  `_outside_unchanged_since_read` (`src/devops_cli/roadmap/refine/refine.py:5443-5462`) compares `extract_section_and_outside(body)[0]` only, so a section that changes during a round does not stop the write today.
  The acceptance criterion of the issue asks that such a change stop the write, so this change adds it.
- `git grep -n "read_hash" -- src/ tests/` prints 8 lines, all in `src/devops_cli/roadmap/refine/refine.py`: the field and its docstring (lines 542 and 575), the 2 constructions (lines 4458 and 4921), the guard and its parameter (lines 5446-5455), and the call (line 5769). No test reads it, so the field changes with no other reader.
- `git grep -n "Reply in a comment" -- src/` prints 1 line, `src/devops_cli/lang/en/messages.py:4526`, and `git grep -n "A reply, a body edit" -- src/` prints 1 line, `src/devops_cli/lang/en/messages.py:3065`. These 2 texts are the whole set of texts that name a reply or a body edit as the way out of a refine wait. Each stays with the waits that those acts end, and the section-hash wait that neither act ends goes.
- `src/devops_cli/roadmap/inbox.py:255-268` `refine_wait_on_person` reads `item.job_record` only, and `src/devops_cli/roadmap/inbox.py:296-302` `_open_new_refine_item` reads the state, the Status and the tracker mark of the item of the listing. The listing holds each body, so the section comparison adds no request.
- `src/devops_cli/roadmap/repair.py:155-161` `_stub_section` already needs `refine.section_hash` to equal the hash of the section, so the pass lists no item whose section refine has not read. Only its docstring (`src/devops_cli/roadmap/repair.py:17-18`) and `docs/roadmap/repair.md:25` say that a person edited the section.
- `uv run pytest -n 4 tests/roadmap/refine/test_roadmap_refine_selection.py tests/roadmap/test_roadmap_inbox.py` passes 64 tests on the tree of this plan.
- The tests of the base that state the removed rule are `tests/roadmap/refine/test_roadmap_refine_selection.py:203-231` (a changed section takes no place), `:234-250` (`check_person_edits` returns the 2 texts) and `:253-270` (`--item` stops with no model call).
- Not confirmed: the live state of the 21 items of the issue, the release that carries the change, and the number of rounds that the 21 items cost after the release.

## Existing Tool Considered

The alternatives check of 2026-12-05 in the block of the issue body gives the verdict `none` with no tool.
Its 4 searches found no open tool or library that reads a changed section of a Markdown body as the input of a planning round: the sources are the pages of the MDN `HashChangeEvent`, `body` and `EditContext` references, which cover a browser event and a text editor and no issue body.
The need is the section hash of refine, which is internal state of this project, so no tool covers it and the change adds no dependency.
The cost is the estimate of the issue: about 150,000 agent tokens and half a day to build the change.
The change deletes `check_person_edits` and its 2 calls, the `__all__` name, the 2 texts of `check_person_edits`, the 3 tests of the old rule, and the field `RefinedItem.read_hash` with its 2 constructions.
