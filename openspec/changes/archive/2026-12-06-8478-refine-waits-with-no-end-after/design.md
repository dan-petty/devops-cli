# Design

## Context

`proposal.md` gives the problem. Four places hold the rule:

- `src/devops_cli/roadmap/refine/refine.py:4089-4098` `check_person_edits` returns a text for a section with no recorded hash and for a section that does not hash as `refine.section_hash`.
  `src/devops_cli/roadmap/refine/refine.py:3832-3835` puts the item on the wait `edit`, and `src/devops_cli/roadmap/refine/refine.py:4633-4649` returns a `RefinedItem` with the step `edit`, an empty proposal and no model call.
- `src/devops_cli/roadmap/refine/refine.py:5443-5462` `_outside_unchanged_since_read` is the check before the write of the body, the marks and the Status.
  It compares the hash of the text outside the refine section, with the block of the alternatives job in it, and it reads the body once.
  `src/devops_cli/roadmap/refine/refine.py:5433-5440` `_body_unchanged_since_read` compares the text outside the section for the writes of the record alone.
- `src/devops_cli/roadmap/inbox.py:255-268` `refine_wait_on_person` lists an open New item whose record names the step `person`, or whose `refine.returned_body_hash` equals `refine.body_hash`, with the clear step "Reply in a comment on #N or edit its body" (`src/devops_cli/lang/en/messages.py:4526`).
- `src/devops_cli/roadmap/repair.py:155-161` `_stub_section` needs the hash of the section to equal `refine.section_hash`, and its docstring (`src/devops_cli/roadmap/repair.py:17-18`) and `docs/roadmap/repair.md:25` call a section that does not hash as recorded the act of a person.

## Goals / Non-Goals

**Goals:**

- A refine section that does not hash as `refine.section_hash` gives the item a round: the round reads the section, plans the item again and records the hash of its new section.
- A section that changes between the read and the write of a round stops the write of that round, with a test that fails on the base.
- `devops roadmap explain` and `devops roadmap inbox` name no wait that a reply or a body edit cannot end.
- `docs/roadmap/refine.md` states the rule, and `docs/roadmap/repair.md`, `docs/roadmap/inbox.md` and the docstring of `src/devops_cli/roadmap/repair.py` agree with it.

**Non-Goals:**

- No backfill of the 21 items of the issue: the first round after the release takes each one, one model call each.
- No change to a wait text, to a record key, to the review of a bot item, to a setting or to a dependency.
- No change to `CONST_ROADMAP_REFINE_RULES_SINCE`: the removed wait is read at selection (`src/devops_cli/roadmap/refine/refine.py:4089`), so no record holds it, and the rules version is read only for a wait on a person and a `failed` step (`src/devops_cli/roadmap/refine/refine.py:3237-3249`, called from `_still_waiting`).
- No change to `_body_unchanged_since_read`, which the writes of the record use.
- No change to the command help, so no `devops docs generate` run.

## Decisions

- **Delete the wait instead of documenting a way out of it.**
  `check_person_edits` has 2 callers (`src/devops_cli/roadmap/refine/refine.py:3832` and `:4634`), and both of them only stop the item.
  The removal makes the selection and the round of one item read the changed section with the body, which the round already does: `refine_one_item` reads the body at `src/devops_cli/roadmap/refine/refine.py:4631` and `collect_context` gets it at `:4652`, so the model sees the changed section with no other change.
- **Compare the whole body before the write.**
  The probe of the proposal shows that a change inside the section leaves the outside hash equal, so the guard of today cannot see it.
  The round records the hash of the whole body that it read in `RefinedItem.read_body_hash`, and the check compares it with the hash of the body that it reads again, the closed form of the body that the round planned from as the second value.
  This compares the outside text, the block of the alternatives job and the section in one read of the body, which keeps the requests of the round as they are (`src/devops_cli/roadmap/refine/refine.py:5453`).
- **Name the field for what it hashes.**
  `RefinedItem.read_hash` (`src/devops_cli/roadmap/refine/refine.py:575`) holds the hash of the text outside the section today, and its docstring says so (`:542`). It becomes `read_body_hash` with the hash of the whole body, at the 2 constructions that reach the write (`:4446` and `:4906`).
  The 2 constructions that write the record alone (`:4258` and `:4863`) keep the default, because `_apply_refined` returns before the check for a `skip_reason`.
- **Keep the repair pass on the same rule.**
  `_stub_section` (`src/devops_cli/roadmap/repair.py:155-161`) already needs the recorded hash, and the write of the pass removes the section (`src/devops_cli/roadmap/repair.py:8-11`).
  A section that refine has not read must not go, so the pass keeps leaving that item, and the documents say that refine has not read the section instead of that a person wrote it.
  The docstring gives one reason for the two-step write that goes with the same read (`src/devops_cli/roadmap/repair.py:25-26`, "a section with no recorded hash reads as a person edit"), so it states the reason that stays: the store writes the body and the record apart.
- **Let the inbox read the section of the body of the listing.**
  The line of the inbox is a promise of an act that ends a wait, and the next round takes an item whose section does not hash as the record, so the item has no wait to name.
  `refine_wait_on_person` compares `body_hashes(item.body)[1]` with `refine.section_hash` and gives no line when the record holds a section hash and the two differ.
  A record with no section hash keeps its line: the item of a person that refine never rounded has no section to compare.
  The listing already holds each body, so the read stays one listing (`docs/roadmap/inbox.md`, "Which repositories it reads").

## Rejected alternatives

- **Keep the stop and document the removal of the section as the way back.**
  The issue's data of 2026-12-04 gives 21 open items in the wait, and the inbox lists none of them as a section wait: `refine_wait_on_person` (`src/devops_cli/roadmap/inbox.py:255-268`) reads the step of the record only, and 7 of the 21 are trackers that it leaves out. Each item would need a manual step, and the facts that the edit corrected would go with the section.
- **Clear `refine.section_hash` on a comment or a body edit.**
  That ends the wait but reads no changed section and records no new hash, so the next round finds `is_unchanged` true (`src/devops_cli/roadmap/body_hash.py:451-457`) and `_still_waiting` (`src/devops_cli/roadmap/refine/refine.py:3521`) gives the old wait of the record again.
- **Compare the hash of the section in a second function beside `_outside_unchanged_since_read`.**
  It reads the body twice: the guard reads it at `src/devops_cli/roadmap/refine/refine.py:5453`, and the GitHub store reads one issue with one REST call (`src/devops_cli/roadmap/stores/github_store.py:22`).
- **List the changed-section item as a wait on a person in the inbox.**
  No act of a person ends that wait, which is the defect of the issue: the record names `person` and the next round takes the item.

## Risks / Trade-offs

- The first round after the release takes the 21 items of the issue, one model call each. The round reads the whole body of each item, which it already does for an item that it takes.
- A person who edits the section while a round runs makes that round skip the item: the guard logs "Skipping #N: the body changed between the read and the write." and `_apply_refined` counts the item as changed (`src/devops_cli/roadmap/refine/refine.py:5766-5775`), so it writes nothing, and the next round takes the item with the person's section. The cost is one round of delay, and no text of the person is lost.
- A Ready item of a bot whose section changed loses the approval of the review (`is_approved`, `src/devops_cli/roadmap/trust.py:81`), and the next round reviews the item again. That is the rule of `roadmap-author-trust` today, and it holds: the round reads the changed section and writes a new one.
- The guard now stops the write for a change of the block of the alternatives job, as it did before, and for a change of the section, which it did not. A round that the guard stops costs one model call and no write.

## Migration Plan

None. No record key, setting or manifest changes, and the change needs no data migration.
After the release reaches the cluster, the next round of the refine row takes each open item whose section does not hash as its record, one model call each.
Until then, an agent ends the wait of one item by moving each corrected fact above the section and writing the body without the section: a body with no section is input for the next round, as `docs/roadmap/refine.md` states for an item that refine has no record of.
