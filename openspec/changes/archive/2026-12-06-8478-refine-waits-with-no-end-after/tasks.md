## 1. A refine section that changed starts a round

Kind: behavior

Reads: `src/devops_cli/roadmap/refine/refine.py` (`_Selection.consider`, `refine_one_item`, `check_person_edits`, `__all__`), `src/devops_cli/roadmap/body_hash.py` (`is_unchanged`, `body_hashes`, `hash_text`), `tests/support/roadmap_refine.py` (`refine_round`, `seed_item`, `require_item`, `MockLLMClient`), `tests/roadmap/refine/test_roadmap_refine_selection.py` and `tests/roadmap/test_roadmap_explain.py`.

Changes: the new tests of `tests/roadmap/refine/test_roadmap_refine_selection.py` state the rule of `roadmap-refine/selection` "A changed refine section is input for the next round", and the new test of `tests/roadmap/test_roadmap_explain.py` states the scenario "A refine section that refine has not read" of `roadmap-explain`. They fail on the tree of the first task, because `check_person_edits` (`src/devops_cli/roadmap/refine/refine.py:4089-4098`) puts the item on the wait `edit` at line 3832 and at line 4634.

- [x] 1.1 Test first: in `tests/roadmap/refine/test_roadmap_refine_selection.py`, delete the 3 tests of the removed rule (`test_an_item_refine_would_skip_for_a_person_edit_takes_no_place`, `test_person_edits_guards` and `test_an_item_a_person_edited_waits_on_a_body_edit_with_no_model_call`, lines 203-270) and the import of `check_person_edits` (line 30). Add `test_a_changed_section_takes_a_round_and_records_its_hash`: seed an open New item with `seed_item`, write a body whose refine section differs from the `refine.section_hash` of the record, run `refine_round`, and assert one model call, a new section in the body, and `refine.section_hash` equal to `body_hashes(body)[1]` of the body that the store holds. Add `test_a_changed_section_under_item_takes_a_round` with `plan_refine(..., item_number=n, model=MockLLMClient())` for the same item, which asserts one call of the model and a new section. Add `test_a_changed_section_item_is_taken_by_refine` to `tests/roadmap/test_roadmap_explain.py`: a New item whose section does not hash as the record gives the refine job `yes`, and the line holds no wait for a body edit.
  Verification: `$ uv run pytest -n 4 tests/roadmap/refine/test_roadmap_refine_selection.py tests/roadmap/test_roadmap_explain.py` (the 3 new tests fail on this tree, and every other test of the 2 files passes)
- [x] 1.2 Delete `check_person_edits` (`src/devops_cli/roadmap/refine/refine.py:4089-4098`), the call in `_Selection.consider` (lines 3832-3835) with the wait `edit` that it appends, the call in `refine_one_item` (lines 4633-4649) with its comment and the `RefinedItem` that it returns, and the name in `__all__` (line 6191). Delete the phrase "items whose section a person edited (`check_person_edits`)" of the module docstring (line 16) and the words "a person edited its section (#1515)" of the docstring of `consider` (lines 3790-3791), and state there that a section that does not hash as `refine.section_hash` is input for the round.
  Verification: `$ uv run pytest -n 4 tests/roadmap/refine tests/roadmap/test_roadmap_explain.py && ! git grep -n check_person_edits src/ tests/`

## 2. A change of the section during a round stops the write

Kind: behavior

Reads: `src/devops_cli/roadmap/refine/refine.py` (`_apply_refined`, `_outside_unchanged_since_read`, `_body_unchanged_since_read`, `RefinedItem`) and `tests/roadmap/refine/test_roadmap_refine_round.py`.

Changes: the test states the scenario "The refine section changes during the round" of `roadmap-refine/writes`. The guard of today compares `extract_section_and_outside(body)[0]` (`src/devops_cli/roadmap/refine/refine.py:5453`), so a change inside the section passes it, and the write then removes the section of the person.

- [x] 2.1 Test first: add `test_a_section_that_changes_during_the_round_is_not_written` to `tests/roadmap/refine/test_roadmap_refine_round.py`: plan a round with `plan_refine`, change one word between the markers of the section of the item through the store, call `apply_refine`, and assert that the body of the item still holds the text of the person, that `changed_count` is 1 and that the round wrote no mark of the item.
  Verification: `$ uv run pytest -n 4 tests/roadmap/refine/test_roadmap_refine_round.py` (the new test fails on this tree)
- [x] 2.2 Rename `RefinedItem.read_hash` to `read_body_hash` (`src/devops_cli/roadmap/refine/refine.py:575`) and hold the hash of the whole body that the round read in it: `hash_text(current_body)` at the construction of the cannot-build result (line 4458) and of the success result (line 4921). Rename `_outside_unchanged_since_read` (lines 5443-5462) to `_whole_body_unchanged_since_read`, compare `hash_text(store.read_issue_body(number))` with that hash, keep the closed form of the body that the round planned from as the second value, and keep one read of the body. Update the docstrings of the field (line 542) and of the guard.
  Verification: `$ uv run pytest -n 4 tests/roadmap/refine`

## 3. The inbox names no wait that no act ends

Kind: behavior

Reads: `src/devops_cli/roadmap/inbox.py` (`refine_wait_on_person`, `_open_new_refine_item`), `src/devops_cli/roadmap/body_hash.py` (`body_hashes`), `src/devops_cli/roadmap/stores/store.py` (`RefineRecordKey`) and `tests/roadmap/test_roadmap_inbox.py`.

Changes: the test states the scenario "A refine section that refine has not read" of `roadmap-inbox`. `refine_wait_on_person` (`src/devops_cli/roadmap/inbox.py:255-268`) reads the record only, so it lists an item whose section the next round takes, with the clear step "Reply in a comment on #N or edit its body" (`src/devops_cli/lang/en/messages.py:4526`).

- [x] 3.1 Test first: add `test_an_item_whose_section_refine_has_not_read_has_no_refine_line` to `tests/roadmap/test_roadmap_inbox.py`: an open New item records `refine.next_step` as `person` and a `refine.section_hash` that its refine section does not hash as, and the output lists no refine line for it, while an item whose section does hash as the record keeps its line.
  Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_inbox.py` (the new test fails on this tree)
- [x] 3.2 In `refine_wait_on_person` (`src/devops_cli/roadmap/inbox.py:255-268`), return no line when the record holds `refine.section_hash` and `body_hashes(item.body)[1]` differs from it, with a comment that names the next round. Keep the line of an item whose record holds no `refine.section_hash`, and keep the read of the listing alone. State the rule in the docstring of the function and in the phrase "from the job record alone" of the module docstring (line 12).
  Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_inbox.py`

## 4. The documents state what a changed section does

Kind: documents

Reads: `docs/roadmap/refine.md`, `docs/roadmap/repair.md`, `docs/roadmap/inbox.md`, `src/devops_cli/roadmap/repair.py` and the table "Where the rules are" at the end of `docs/roadmap/refine.md`.

Changes: the documents say what the change folder states in `specs/roadmap-refine/selection`, `specs/roadmap-refine/writes`, `specs/roadmap-inbox`, `specs/roadmap-explain` and `specs/roadmap-repair`.

- [x] 4.1 In `docs/roadmap/refine.md`, add to the paragraph on the refine section that a section which does not hash as `refine.section_hash` is input for the next round: refine reads it with the body, plans the item again, writes a new section and records its hash, and a round that finds the section changed after its read writes nothing. Extend the row "The limit, the cap of comments, the items of an account without write access" of the table "Where the rules are" with the changed section.
  Verification: `$ uv run devops docs check`
- [x] 4.2 Reword the bullet "A person edited the refine section, so its hash differs from the recorded hash." of `docs/roadmap/repair.md` (line 25) to say that the section does not hash as `refine.section_hash`, that the pass leaves the item because its write removes the section, and that the next refine round reads it. Add the rule to `docs/roadmap/inbox.md` under "New items that wait on a person in refine": an item whose section does not hash as the record has no line.
  Verification: `$ uv run devops docs check && uv run pytest -n 4 tests/docs/test_docs.py`
- [x] 4.3 Reword the docstring of `src/devops_cli/roadmap/repair.py` (lines 8-26) to the same rule: the pass leaves an item whose refine section does not hash as `refine.section_hash`, because its write removes a section that refine has not read, and the next round reads it. Reword the sentence "a section with no recorded hash reads as a person edit" (lines 25-26) to say that the write goes in two steps because the store writes the body and the record apart, and that either order is safe because a section with no recorded hash is input for the next round.
  Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_repair.py`

## 5. The checks of the repository pass

Kind: gate

- [x] 5.1 Run the lint target and correct each finding.
  Verification: `$ make lint`
- [x] 5.2 Run the validation of the change and the suite of the roadmap package.
  Verification: `$ uv run devops openspec validate 8478-refine-waits-with-no-end-after --strict && uv run pytest -n 4 tests/roadmap`

## Workflow follow-up

- Pending an agent: after the release that carries this change reaches the cluster, run `uv run devops roadmap explain <number>` for each open item of the list of #8478 (#3600, #4573, #4575, #4602, #4616, #4733, #4736, #4767, #5242, #5325, #5328, #5330, #5348, #5356, #6042, #6129, #6442, #6563, #6592, #6746 and #6768) and post one comment on #8478 with the refine verdict of each item: no item reports the wait for a body edit whose detail says that the section's hash differs from the recorded one, and each item that is still open reports that refine takes it or that another wait holds it.
- Pending a person: review the diff in tuicr (tuicr -r <base>..HEAD).
