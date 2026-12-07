# Design

## Decisions

- Define `plan_older_than_text(item: Item) -> bool` next to `body_hashes` in `src/devops_cli/roadmap/body_hash.py`, and call it from `review_facts.read_facts`, `_Judge.judge`, and `prepare_implement`.
- Extend `ImplementTarget`, `AgentInput`, and `ImplementState` with defaulted fields (`plan_older: bool = False`, plus `text_hash: str = ""` on `ImplementState`) so existing callers and test fixtures stay backward-compatible.
- In `_implement_verdict` (`explain.py`), when the item is selected and `target.plan_older` is `True`, return `JobVerdict(True, MESSAGES.roadmap.implement_explain_plan_older)`.
- In `_describe`, order summary candidates for marked runs (`state.plan_older`) as `## Summary` -> `## What Changes` -> `state.plan_summary`.
- In `_publish_done`, write `StageRecordKey.TEXT_HASH: state.text_hash` together with `ImplementRecordKey.CHECKED_SHA` when `state.plan_older` and `state.text_hash` are set.

## Rejected alternatives

- Returning edited items to `New`: blocked whenever the plan is already on the default branch and adds a second plan PR.
- Unconditional prompt instruction without tracking `stage.text_hash`: cannot distinguish stale plans from valid refinements and leaves PR titles stale.
