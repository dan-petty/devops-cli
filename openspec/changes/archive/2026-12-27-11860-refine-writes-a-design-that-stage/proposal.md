# Proposal

## Why

The refine job writes its `Proposed design` section without the check that stage selection makes on the same text (#11860). Stage selection leaves an item out when `redact_text` changes the issue title or the body (`_secret` of `src/devops_cli/roadmap/stage/stage.py:619`), and refine has no call of `redact_text` or `find_secret` (`git grep -n "redact_text\|find_secret" src/devops_cli/roadmap/refine/` prints no line). So when a design reply gives an example value that the secret mask changes, refine writes it, marks the item Ready, and the stage job leaves the item out in each round with no comment on the issue. The open item #11817 holds a design that refine wrote and the stage job then refuses.

## What Changes

- Refine runs `find_secret`, which compares `redact_text` with its input, on the `Proposed design` section that a design reply would write, before the section reaches the issue.
- When the check fails, refine asks the proposal model one more time for a design whose section `redact_text` leaves unchanged. The second request names the first changed line and mask label and holds no changed text.
- When both design replies fail the check, refine writes no design section, sets the next step `edit`, keeps the item not Ready, and posts a comment with the first changed line and mask label from `find_secret`.
- Before refine marks an item Ready, it runs the same `redact_text` equality check as stage selection on the assembled body, which holds the existing body text and the new section. A failure keeps the item not Ready, sets the next step `edit`, and posts a comment with the first changed line and mask label.
- An item whose title fails the check waits with no model call, as an item with an unlisted title type does. The correction of the title ends the wait.
- An item that is Ready already gets no new round from this check. A run with `--item` and `--confirm` gives an item such as #11817 a readable design.
- `docs/roadmap/refine.md` states the reply check, the retry, the `edit` comment and the check before the Ready mark.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `roadmap-refine/proposal`: added requirements state that refine checks the rendered design section of a reply before write, asks the model once for a replacement reply, and returns the item with an `edit` comment when every reply fails the check.
- `roadmap-refine/writes`: added requirements state that the check runs on the assembled body before the Ready mark, that an item whose title fails waits, and that a Ready item is one whose written title and body `redact_text` leaves unchanged.

## Impact

- Source: `src/devops_cli/roadmap/refine/refine.py`, `src/devops_cli/lang/en/messages.py`.
- Tests: `tests/roadmap/refine/test_roadmap_refine_round.py`.
- Documents: `docs/roadmap/refine.md`.
- No new dependency, command, option, setting, manifest, metric or egress. The change calls `redact_text` and `find_secret` of `src/devops_cli/security/sanitizer.py`, which the project already owns.
- The rules version `CONST_ROADMAP_REFINE_RULES_SINCE` does not move. It gives a new round to items that wait on a person or a blocker, which this check does not change.

## Feasibility

**Premise verdict:** holds

- Stage selection leaves an item out when `redact_text(text) != text` for `item.title` or `item.body` (`src/devops_cli/roadmap/stage/stage.py:619-621`), with the reason `MESSAGES.roadmap.stage_left_secret`.
- Refine has no secret check: `git grep -n "redact_text\|find_secret" src/devops_cli/roadmap/refine/ --include='*.py'` prints no line.
- The write of the status Ready has one site, `if r.is_ready` of `_apply_refined` (`src/devops_cli/roadmap/refine/refine.py:7809`), and `finish_round` sets `is_ready` from the review verdict (`refine.py:6345`) before it assembles `new_body` (`refine.py:6419`).
- The design reply has a natural retry point in `draft_round` (`refine.py:6142`), which calls the proposal model and then `_investigated_draft`.
- `find_secret` (`src/devops_cli/security/sanitizer.py:1094`) returns a `SecretMatch` with the 1-based line and the `<masked-...>` label of the first change by `redact_text`, and the label inside a code span survives `sanitize_text` (a plan probe of `sanitize_text` returns the same text).

## Existing Tool Considered

The alternatives check of 2026-12-27 records the verdict `none`: no open tool covers this need, because the change wires the project's own `redact_text` and `find_secret` into the refine job. Build cost: about 60 lines of code in `refine.py`, 4 new message strings, about 130 lines of tests and about 35,000 tokens. Internal code deleted: none.
