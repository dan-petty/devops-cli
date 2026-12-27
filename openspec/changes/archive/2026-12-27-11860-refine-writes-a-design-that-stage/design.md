# Design

## Context

See `proposal.md` for the problem. The facts that shape the design:

- Stage selection leaves an item out when `redact_text` changes its title or body (`_secret` of `src/devops_cli/roadmap/stage/stage.py:619-621`). The predicate is `any(redact_text(text) != text for text in (item.title, item.body))`.
- Refine has no call of `redact_text` or `find_secret` (`git grep -n "redact_text\|find_secret" src/devops_cli/roadmap/refine/ --include='*.py'` prints no line).
- `find_secret` (`src/devops_cli/security/sanitizer.py:1094`) returns a `SecretMatch` with the 1-based line and the `<masked-...>` label of the first change that `redact_text` makes. `redact_text` is the same function at `src/devops_cli/security/sanitizer.py:1066`.
- A refine reply is `RefineReply`; a design reply holds a `RefinementProposal` (`src/devops_cli/roadmap/refine/refine.py:489`), which has no title field. Refine writes no issue title; `_apply_refined` writes the body and the Status. The design text is the rendered section from `render_proposal_section` (`refine.py:3384`).
- `draft_round` (`refine.py:6142`) is the one place that calls the proposal model, then `_investigated_draft` (`refine.py:5641`). `decide_round` (`refine.py:6174`) turns a draft into a `RoundDecision` or an early `RefinedItem`. `finish_round` (`refine.py:6331`) assembles `new_body` (`refine.py:6404`) and sets `is_ready` (`refine.py:6351`). `_apply_refined` writes the status Ready only at `if r.is_ready` (`refine.py:7809`).
- `step_comment` puts `details[0]` into the comment for the next step `edit` (`refine.py:3070-3071`). `finish_round` runs each detail through `sanitize_text` (`refine.py:6377`). A mask label inside a code span is unchanged by `sanitize_text`.
- `judge_findings` of the proposal request is the described place for the failure of the earlier reply: `src/devops_cli/ai/tasks/roadmap_refine_proposal.md` tells the model to fix each entry and never to give the same proposal again. `judge_findings_need_facts` (`refine.py:2557`) starts investigation only for an entry that names a fact kind in code marks.
- `CONST_ROADMAP_REFINE_RULES_SINCE` (`src/devops_cli/config/constants.py:4101`) sets the version of the rules that set a next step. `docs/roadmap/refine.md:55` states that a pull request which changes such a rule sets a later time in the constant.

## Goals / Non-Goals

**Goals:**

- A design reply whose rendered section `redact_text` changes is not written.
- Refine asks the model once for a replacement design, and names the first changed line and mask label.
- A repeated masked reply returns the item with the next step `edit`, a comment with the line and label, and no Ready mark.
- Before a Ready mark, refine runs the stage predicate on the assembled body, and an item whose title fails gets no round.
- An item that refine marks Ready passes the stage secret check.

**Non-Goals:**

- No change to `render_proposal_section`, to `redact_text`, to `find_secret`, to the stage selection rule or to the sanitizer.
- No new check of a `cannot_build` reply, of the text that a deferred part files (intake refuses it at `src/devops_cli/roadmap/intake/intake.py:292`) or of comments outside the refine comment.
- No new setting, command or metric.

## Decisions

### D1: One predicate, reused from the sanitizer and stage selection

Refine calls `find_secret` from `devops_cli.security.sanitizer`. It runs `redact_text` and gives the first changed line and label. The reply check and the final check both use it, so refine and stage share one source of truth for stage readability (`stage.py:620`). The label in a message is written inside a code span, so `finish_round`'s `sanitize_text` keeps it; the probe `sanitize_text("...: `<masked-github-token>`.", set())` returns the same string.

### D2: The reply check and its one retry live in `draft_round`

`draft_round` splits into `_draft_call`, which is the present model call and `_investigated_draft`, and a caller that runs it up to two times:

1. `_draft_call(round_, ...)` returns a draft. `_draft_secret(round_, draft)` returns `None` when the reply is a `cannot_build` or when `find_secret` finds no change in `render_proposal_section(reply.proposal, [], round_.sha, set(draft.allowed_urls))`. Otherwise it returns the `SecretMatch`.
2. On a match, `draft_round` builds `retry_round = replace(round_, request=_with_secret_finding(round_.request, match))` and calls `_draft_call(retry_round, ...)` one more time. `_with_secret_finding` copies the request and appends `MESSAGES.roadmap.refine_secret_retry.format(line=..., label=...)` to its `judge_findings`. The note names the line and label and holds no changed text. The prompt already tells the model to fix each entry of `judge_findings` and never to repeat the proposal.
3. The returned draft is the second draft, with `design_secret` set to `_draft_secret(round_, second)` (so `None` when the replacement passes). The first draft is never returned. `RoundDraft` gains the field `design_secret`, of type `SecretMatch | None` with default `None`.

The retry stays within one call of `draft_round`, so a proposal run makes at most two calls of the proposal model for the retry, beside the existing schema retry of `_REPLY_RETURNS` (`refine.py:455`). The note of `judge_findings` holds no backticked fact kind, so `judge_findings_need_facts` keeps the retry free of the extra investigation facts.

### D3: A repeated masked reply is an early `edit` result of `decide_round`

After the job-failure branch of `decide_round`, a draft whose `design_secret` is set returns `_design_secret_edit(round_, draft)` before blockers and before the review. It mirrors `_adr_conflict_edit` (`refine.py:5852`): `new_body=round_.body`, `is_ready=False`, `next_step=NextStep.EDIT`, `step_details=(detail,)`, and `reason_comment=step_comment(round_.item, NextStep.EDIT, (detail,))` with the detail from `MESSAGES.roadmap.refine_secret_line`. The design section is not written, because `new_body` is the current body. `_apply_refined` posts the comment and sets no Ready mark, since `r.is_ready` is false. A job failure (an investigation stop, for example) stays first and writes no body and no comment, as `docs/roadmap/refine.md:181` states.

### D4: The final check is in `finish_round`, after the body is assembled

After the appended section gives `new_body` and after the too-big check (`refine.py:6406`), when `is_ready` is still true after a review refusal and a deferral refusal, `finish_round` runs `find_secret` on `new_body`. The predicate is the one of `_secret` of stage selection. On a match, `finish_round` sets `is_ready=False`, `step=NextStep.EDIT`, `blocked_by=()` and `details=(sanitize_text(detail, allowed_urls),)`, with the detail from `MESSAGES.roadmap.refine_secret_line` that names the body, the line and the label. The comment comes from `step_comment` on `NextStep.EDIT` and holds the detail. The new section is still written, because the reply passed the reply check; only the Ready mark and the next step change. A Ready item that refine finds not ready goes back to New through the existing branch of `_apply_refined` (`refine.py:7822`).

### D5: An item that is Ready already gets no new round

The selection does not read the mask for a Ready item. A round can leave such an item Ready with the same text: `owns_status` is false when a person set the label, so `_apply_refined` keeps the Status. Each sweep would then pay for a round. A staged item also keeps the Status Ready, and a round would return it to New under its open plan. A run with `--item` and `--confirm` refines the item one time, and an edit of the text outside the design brings it back.

A later `CONST_ROADMAP_REFINE_RULES_SINCE` does not help. It would give a paid round to each item that waits on a person or on a blocker, and this check changes none of these waits.

### D6: A title that fails waits before the round

No design reply can correct a title, and the hashes of an item do not hold its title. An `edit` step that a title sets would thus not end when the title is corrected. `_title_wait` holds the item back in the selection, beside the wait for an unlisted title type, and reads the title in each round.

### D7: The early `edit` result records what the round read

`_design_secret_edit` records the hash of the answers of resolve, the owner answer, the read time and the counts of the round, as `finish_round` does. Without the hash, `resolve_answers_changed` stays true and each sweep asks the model again.

Refine does not take back a Ready that a person set. The selection took such an item in each sweep, as an item with no design or as a bot item with no approval. `_awaits_edit` now ends these two reasons while the edit that refine asked for is open. The other reasons stay: an edit of the body, a trusted comment and new answers of resolve each bring the item back.

### Census of the `RefinementProposal` fields

A probe of `RefinementProposal.model_fields` lists 11 fields; the nested `AcceptanceCriterion` has 5 fields and `QuestionAnswer` has 6. Each field of the reply that the reply check guards or allows:

| Field | Decision |
| :--- | :--- |
| `problem_statement` | Restricted: text that `render_proposal_section` writes, so the reply check reads it |
| `acceptance_criteria` | Restricted: 5 fields (`name`, `requirement`, `scenario`, `when`, `then`), all text that the section writes |
| `existing_tool` | Restricted: text that the section writes |
| `key_questions` | Restricted: `question`, `answer`, `sources` and `options` are text that the section writes; `kind` is an enum and `body_question` is a bool, so neither holds free text |
| `fits_one_pr` | Allowlisted: a bool; the section writes its sentence, no model text |
| `split_offs` | Restricted: text that the section writes when `fits_one_pr` is false |
| `suspected_block` | Restricted: text that the section writes |
| `wait_until` | Allowlisted: a datetime; it sets only the step `date` |
| `dependencies` | Allowlisted: issue numbers only, no free text |
| `block_paths` | Allowlisted: paths only; the section writes them only in `finish_round`, where the final check covers them |
| `deferred` | Allowlisted: parts are filed as new issues and never enter the item body; intake refuses a part whose text looks like a secret (`intake.py:292`) and `_plan_deferrals` returns the refusal (`refine.py:6807-6808`) |

The guard on the Ready mark is the one write site `if r.is_ready` of `_apply_refined` (`git grep -n "if r.is_ready" src/devops_cli/roadmap/refine/refine.py` prints one line, `refine.py:7809`).

## Rejected alternatives

- **Raise in a validator of `RefineReply` to get the retry of pydantic-ai.** The schema retry sends the schema report, and a second masked reply raises a validation error out of `client.chat_structured`. `draft_round` turns only `CannotBuild` into a reply, so the round ends as a failed model call through the job-failure path, which writes no comment and sets no `edit` step. The acceptance criteria require the comment and the `edit` step when every reply fails, and require no changed text in a report. Evidence: `_REPLY_RETURNS = 1` (`refine.py:455`), `_reply_outcome` (`refine.py:5487`), and `draft_round` (`refine.py:6142-6164`).
- **Check only when the section is written, in `finish_round`.** The round could not ask the model for a replacement reply, so an item whose reply holds a masked example would write no design in any round and would never get a readable design. The issue asks for a replacement reply.
- **Ask for another design reply when the final check fails on existing body text.** Existing body text outside the refine section is not from the design reply, so a new reply cannot change it, and each round would spend another model call on text that a person must edit. Evidence: `finish_round` keeps `outside` of the current body (`refine.py:6401-6404`).
- **Leave the Ready mark and rely on stage selection.** That is the reported defect: stage leaves the item out with `stage_left_secret` and posts no comment (`stage.py:619-621`, `docs/roadmap/refine.md:57`).

## Risks / Trade-offs

- A round with a masked first reply spends one extra proposal model call. The retry is bounded at one per `draft_round`.
- A Ready item from before this change whose body fails the check stays out of the stage job until a run with `--item` and `--confirm`, or an edit.
- The check reads the rendered section without `block_paths` and `open_questions`; the final check reads the whole assembled body, so a match that they add still stops the Ready mark, without a model retry.

## Open Questions

None.
