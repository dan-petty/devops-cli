# Proposal

## Why

Refine accepts a `cannot_build` reply whose `reason` and `evidence` hold only stub text, and it writes that stub on the item as the next step (#12038).

`CannotBuild.reason` and `CannotBuild.evidence` are `ReplyText` (`src/devops_cli/roadmap/refine/refine.py:519-520`), so they pass through `is_placeholder` (`src/devops_cli/roadmap/pull_form.py:154-158`). `is_placeholder` refuses a text only when the whole text is one of the 29 entries of the fixed list `_PLACEHOLDERS` (`src/devops_cli/roadmap/pull_form.py:97-130`), after the punctuation at its two ends is removed, or when the text starts with `not yet:`. A stub of one more word passes. A plan-run probe printed `True False False` for `is_placeholder("placeholder")`, `is_placeholder("Placeholder reason.")` and `is_placeholder("Placeholder evidence.")`.

On 2026-12-25 at 09:46 UTC, refine wrote such a reply on issue 1373 of dan-petty/homelab as the next step of the item: `agent_command` `echo test`, reason `Placeholder reason.`, evidence `Placeholder evidence.`. The record holds `refine.judge: approved`, the comment replaced the next step of 2026-12-14 that named the stage job, and an agent must now run a command that does nothing. The body still holds the complete design, and the item is one of the 4 items that keep the alert `RoadmapServiceItemStuck` active in dan-petty/homelab.

## What Changes

- `is_placeholder` gains a first-word rule. A text is a placeholder when its first word, after the leading whitespace and punctuation of `_PLACEHOLDER_EDGES` and without case, is one of the 6 words of the new module-level table `_PLACEHOLDER_LEAD_WORDS` in `src/devops_cli/roadmap/pull_form.py`. A helper `_first_word` reads that word. The exact-match rule of the text and the `not yet:` rule keep their behavior.
- The 29 entries of `_PLACEHOLDERS` are decided one by one (design D2). The correction of 2026-12-28 in the item narrows the first-word table to the 6 words that say that the text is a stub: `placeholder`, `lorem`, `tbd`, `todo`, `wip` and `fixme`. `lorem ipsum` and `placeholder not final` come through the first words `lorem` and `placeholder`. `_PLACEHOLDERS` keeps the 22 entries that a real text can start with: `x`, `y`, `xx`, `xxx`, `foo`, `bar`, `n/a`, `na`, `test`, `none`, `nothing`, `summary`, `description`, `title`, `body`, `why`, `text`, `probe`, `ignore`, `pending`, `draft` and `temporary`. The fixed list therefore loses 7 entries, which the first-word table covers.
- A sentence that uses a placeholder word after its first word stays valid, such as `The placeholder of the template stays in the body.`. The real texts of `tests/roadmap/test_roadmap_pull_form.py:130-147` stay valid, which include `Draft the release notes`, `Ignore the pending items`, `None of the tests pass.`, `Test results show a pass.`, `- [x] The test passes.`, `x is None when the file is empty`, `Y axis has no unit`, `N/A: the change adds no tool` and `bar chart loses its labels`.
- No other code changes. `ReplyText` (`src/devops_cli/roadmap/pull_form.py:161-174`) and `CannotBuild` (`src/devops_cli/roadmap/refine/refine.py:513-523`) take the rule as they are. A `cannot_build` reply with a stub reason or evidence fails the schema with the type `placeholder_text`, goes back to the model once as a `placeholder` reply does (`src/devops_cli/roadmap/refine/refine.py:772-812`), and on a second stub reply is a placeholder failure of the item that writes no record mark, no comment and no body. The record keeps its next step.
- Add tests to `tests/roadmap/test_roadmap_pull_form.py` and `tests/roadmap/refine/test_roadmap_refine_placeholder.py` for the texts of the issue, a new stub, the leading punctuation and case, the valid sentence, the real texts with a first word of `_PLACEHOLDERS` and the `cannot_build` round.
- The change alters observable behavior of a model reply and of a pull request body, so it carries a spec delta on two capabilities: `pull-request-form`, which owns the placeholder rule of `roadmap/pull_form.py`, and `roadmap-refine-cannot-build`, which owns the `cannot_build` reply.
- Fits one pull request.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `pull-request-form`: `is_placeholder` refuses a text whose first word is a placeholder word, and it keeps a sentence that uses the word later valid.
- `roadmap-refine-cannot-build`: a `cannot_build` reply refuses a `reason` or `evidence` whose first word is a placeholder word, and the round keeps the stored next step.

## Impact

- Changed source: `src/devops_cli/roadmap/pull_form.py`.
- Tests: `tests/roadmap/test_roadmap_pull_form.py`, `tests/roadmap/refine/test_roadmap_refine_placeholder.py`.
- Spec deltas: `openspec/changes/12038-refuse-a-stub-text-as-the/specs/pull-request-form/spec.md` and `openspec/changes/12038-refuse-a-stub-text-as-the/specs/roadmap-refine-cannot-build/spec.md`.
- `is_placeholder` has these call sites outside its own module. `ReplyText` (`src/devops_cli/roadmap/pull_form.py:172-185`) covers each free-text field of the refine reply and the `reason` of a judge finding. `summary_problems` (`:200`) and `_text_problems` (`:322`) read an issue title and the body of a plan pull request. `_stub_section` of repair (`src/devops_cli/roadmap/repair.py:165`) reads the problem statement and the existing-tool answer of a refine section, and `_filler_return` (`:151`) reads the evidence of a stage return. `_reports_placeholder` of the stage verify (`src/devops_cli/roadmap/stage/stage_verify.py:526`) reads the quote of a finding. `_judge_completeness` of the stage job (`src/devops_cli/roadmap/implement/implement_pull.py:219`) covers the title summary and body of a stage plan. A real text of each of them starts with a word of `_PLACEHOLDERS` that is no lead word, such as `N/A: the change adds no tool`, `- [x] The test passes.` or `bar chart loses its labels`, so only a stub changes its answer.
- No new package, setting, command, message, manifest or network egress. No document changes: no command, option or message under `src/devops_cli/commands/` or `src/devops_cli/lang/` changes.

## Feasibility

**Premise verdict:** holds

- `src/devops_cli/roadmap/pull_form.py:154-158` compares the whole text with the fixed list `_PLACEHOLDERS` (`:97-130`) and with the lead `not yet:` (`:134`), as the issue states. The file on `origin/main` on 2026-12-28 is the code that wrote the comment of the issue.
- The plan-run probe `uv run python -c "from devops_cli.roadmap.pull_form import is_placeholder; ..."` printed `True False False` for `is_placeholder("placeholder")`, `is_placeholder("Placeholder reason.")` and `is_placeholder("Placeholder evidence.")`. The reproduction steps of the issue hold.
- The same Python session printed `29` and the sorted entries of `_PLACEHOLDERS`: `bar, body, description, draft, fixme, foo, ignore, lorem ipsum, n/a, na, none, nothing, pending, placeholder, placeholder not final, probe, summary, tbd, temporary, test, text, title, todo, why, wip, x, xx, xxx, y`. Design D2 decides each of the 29.
- The existing tests confirm that a stub text passes the schema today and that a placeholder reply writes nothing: `tests/roadmap/refine/test_roadmap_refine_placeholder.py` holds `test_two_placeholder_replies_write_nothing_and_ask_no_person`, and `tests/roadmap/test_roadmap_pull_form.py:130-147` holds the 7 real texts that must stay valid on the base.
- Fits one pull request.

## Existing Tool Considered

The alternatives check of 2026-12-28 in the #12038 body records verdict `none` and names no tool. The need is a check of an internal text of a model reply in `is_placeholder`, and no maintained library covers it. This change edits one predicate and its two module-level tables and adds its tests. Cost: about 2,500 tokens to write the predicate, the tables and the tests, about 700 tokens to keep and fix them, and under 40 minutes of elapsed time.

Internal code deleted: 7 entries leave the fixed list `_PLACEHOLDERS` (`src/devops_cli/roadmap/pull_form.py:97-130`) because the first-word table covers them (`placeholder`, `tbd`, `todo`, `wip`, `fixme`), and the deletion of `lorem ipsum` and `placeholder not final` follows on the first words `lorem` and `placeholder`. The correction of 2026-12-28 keeps `x`, `y`, `xx`, `xxx`, `foo`, `bar`, `n/a` and `na` in the fixed list. No function, class, module or test is deleted.
