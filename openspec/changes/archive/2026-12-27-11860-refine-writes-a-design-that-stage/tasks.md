# Tasks

## 1. The secret check on a design reply and on the Ready mark

Kind: behavior. Reads: `src/devops_cli/roadmap/stage/stage.py`, `src/devops_cli/security/sanitizer.py`, `src/devops_cli/ai/tasks/roadmap_refine_proposal.md`. Changes: `src/devops_cli/roadmap/refine/refine.py`, `src/devops_cli/lang/en/messages.py`, `tests/roadmap/refine/test_roadmap_refine_round.py`.

- [x] 1.1 Add the four tests to `tests/roadmap/refine/test_roadmap_refine_round.py` and run them before the code change. Build a masked example value at runtime with string concatenation, as the deferred-part test of `tests/roadmap/refine/test_roadmap_refine_deferred.py` does, so the test file itself holds no masked text.
  - `test_a_masked_design_reply_is_replaced_by_a_readable_reply`: queue a first design reply whose criterion `then` holds the masked value and a second clean design reply; run the round; assert the status is Ready, the body holds the second design and not the first, the proposal model got two calls, the `judge_findings` of the second request holds the line number and mask label from `find_secret` on the first rendered section, and no request holds the masked value.
  - `test_two_masked_design_replies_write_no_design_and_return_the_item_on_edit`: queue two masked design replies; run the round; assert `refine.next_step` is `edit`, the status is not Ready, the body holds no `## Proposed design` section and equals the body before the round, the refine comment holds the line number and mask label from `find_secret`, and the model got two proposal calls.
  - `test_a_masked_existing_body_text_prevents_the_ready_mark`: give the item existing body text with the masked value and a clean design reply; run the round; assert the section is written, the status is not Ready, `refine.next_step` is `edit`, and the refine comment holds the line number and mask label from `find_secret`.
  - `test_a_ready_item_passes_the_stage_secret_check`: run a clean item and a clean design reply to Ready; assert the status is Ready and `redact_text` leaves the stored issue title and body unchanged.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/refine/test_roadmap_refine_round.py` (the four tests fail before the change)
- [x] 1.2 Add two messages to `MESSAGES.roadmap` in `src/devops_cli/lang/en/messages.py`. `refine_secret_line` holds the place (`{where}`), the 1-based line (`{line}`) and the mask label (`{label}`) inside a code span, such as ``The {where} at line {line} holds text that the secret mask changes: `{label}`.``. `refine_secret_retry` tells the model that the earlier reply has text at line `{line}` that the secret mask changes (`{label}`), and asks for a new reply whose design the mask changes in no text; write the label there with no code span.
  - Verification: `$ uv run python -c "from devops_cli.lang.en.messages import MESSAGES; assert MESSAGES.roadmap.refine_secret_line and MESSAGES.roadmap.refine_secret_retry"`
- [x] 1.3 In `src/devops_cli/roadmap/refine/refine.py`, import `SecretMatch` and `find_secret` from `devops_cli.security.sanitizer`; add the field `design_secret` to `RoundDraft` with type `SecretMatch | None` and default `None`; add `_draft_secret(round_, draft)` that returns `None` for a `cannot_build` reply else `find_secret` of `render_proposal_section(draft.reply.proposal, [], round_.sha, set(draft.allowed_urls))`; split the body of `draft_round` into `_draft_call` and make `draft_round` call `_draft_call` once, then once more with `replace(round_, request=_with_secret_finding(round_.request, match))` when `_draft_secret` matches; `_with_secret_finding` appends `MESSAGES.roadmap.refine_secret_retry.format(line=..., label=...)` to a copy of `judge_findings`; return the second draft with `design_secret` from `_draft_secret` and never return the first masked draft. In `decide_round`, after the `if failure is not None` branch, return `_design_secret_edit(round_, draft)` when `draft.design_secret` is set. `_design_secret_edit` mirrors `_adr_conflict_edit`: `new_body=round_.body`, `is_ready=False`, `next_step=NextStep.EDIT`, `step_details=(detail,)` and `reason_comment=step_comment(round_.item, NextStep.EDIT, (detail,))`, with `detail` from `MESSAGES.roadmap.refine_secret_line` whose `where` is `design section`.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/refine/test_roadmap_refine_round.py`
- [x] 1.4 In `finish_round` of `src/devops_cli/roadmap/refine/refine.py`, after the `len(new_body)` check and only while `is_ready` is true, run `find_secret` on `item.title` and then on `new_body`; on a match set `is_ready=False`, `step=NextStep.EDIT`, `blocked_by=()` and `details=(sanitize_text(detail, allowed_urls),)` where `detail` is `MESSAGES.roadmap.refine_secret_line` with `where` `title` or `body`, the line and the label. Leave the rendered section in `new_body` so the round writes the design that passed the reply check.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/refine/test_roadmap_refine_round.py`
- [x] 1.5 Run `uv run devops docs generate` and commit any generated document that changed.
  - Verification: `$ uv run devops docs check`

## 2. The rules version

Kind: behavior. Reads: `src/devops_cli/config/constants.py`. Changes: `src/devops_cli/config/constants.py`, `tests/roadmap/refine/test_roadmap_refine_person_wait.py`.

- [x] 2.1 Add `test_refine_rules_since_is_later_than_2026_12_15` to `tests/roadmap/refine/test_roadmap_refine_person_wait.py` beside `test_refine_rules_since_is_later_than_2026_12_09` (line 685): it asserts that `constants.CONST_ROADMAP_REFINE_RULES_SINCE > datetime(2026, 12, 15, 0, 0, tzinfo=UTC)` and names #11860 in its docstring. Run it before the constant change: it fails.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/refine/test_roadmap_refine_person_wait.py -k rules_since`
- [x] 2.2 Set `CONST_ROADMAP_REFINE_RULES_SINCE` in `src/devops_cli/config/constants.py` to `datetime(2026, 12, 27, 0, 0, 0, tzinfo=UTC)`, and add a comment above it that names #11860 and says this rule sets the step `edit` where older rules set Ready, so each item whose `refine.rules` is older gets one new round.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/refine/test_roadmap_refine_person_wait.py -k rules_since`

## 3. Documents

Kind: other. Changes: `docs/roadmap/refine.md`.

- [x] 3.1 In `docs/roadmap/refine.md` under `## What refine writes` (from line 5), state that refine checks the rendered design section of a reply with `redact_text` before write; that it asks the model once more, with the first changed line and mask label from `find_secret`, when the mask changes the section; that every reply that fails the check returns the item on `edit` with a comment that names the line and label and with no design section; and that before a Ready mark refine runs the same check as stage selection on the issue title and the assembled body, returning the item on `edit` with a comment when it fails. In the paragraph at line 37, change the value `2026-12-15T00:00:00+00:00` to `2026-12-27T00:00:00+00:00`, name #11860, and say that a Ready item whose body holds a masked value gets one new round under the new rule.
  - Verification: `$ ! git grep -n -F '2026-12-15T00:00:00+00:00' -- docs/roadmap/refine.md`
  - Verification: `$ uv run devops docs check`

## Workflow follow-up

- Pending a person: review the diff in tuicr (`tuicr -r origin/main..HEAD`).
- Pending an agent: after the merge, run `uv run pytest -n 4 tests/roadmap/refine/test_roadmap_refine_round.py tests/roadmap/refine/test_roadmap_refine_person_wait.py` and post that both pass in one comment on #11860.
