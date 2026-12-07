# Design

## Decisions

- Use `claimed_by(item)` (`src/devops_cli/roadmap/claim.py:93-98`) as the single claim check across `refine` (`_Selection.consider` and `_select_single_candidate`), `alternatives` (`_is_eligible`), and `resolve` (`_is_eligible_item`). It treats `owner/agent` and `owner/human` as claims against the Service and returns `None` for `owner/service`.
- In `refine`, record `WaitingItem(item, NextStep.NONE, (MESSAGES.roadmap.item_left_claimed.format(owner=owner),))` before tracker or author checks so `refine_left_out` and `devops roadmap explain` report the claim reason cleanly without writing notices or reading comments.

## Rejected alternatives

- Keeping `refine --item` free of the claim check: rejected because the Service comment-triggered path `_refine_one` calls `refine` with `item_number`, so leaving it unchecked leaves claimed items exposed.
- Adding a bespoke label check in each row: rejected because `claimed_by` is already the canonical helper used by `stage`, `implement`, `split`, `premise`, and `repair`.
