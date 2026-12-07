## ADDED Requirements

### Requirement: Selection marks plans older than item text
`_Judge.judge` SHALL set `plan_older=True` on `ImplementTarget` when `stage.text_hash` differs from `body_hashes(item.body)[0]` and `review.text` does not equal the current hash. `render_implement_plan` and `explain_item` SHALL state that the run revises the plan.

#### Scenario: Planned and Staged items with changed text after stage.text_hash
- **WHEN** `stage.text_hash` differs from `body_hashes(item.body)[0]` and `review.text` is absent or stale
- **THEN** `_Judge.judge` sets `plan_older=True` and `explain_item` names the text change; equal hashes, missing `stage.text_hash`, or matching `review.text` leave `plan_older=False`
