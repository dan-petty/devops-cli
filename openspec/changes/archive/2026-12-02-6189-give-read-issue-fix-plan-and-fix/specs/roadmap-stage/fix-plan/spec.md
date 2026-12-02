## ADDED Requirements

### Requirement: Fix-plan revision item comments
The fix-plan revision (`revise_plan` called from `fix_plan`) SHALL receive the trusted comments of the item in the `#6167` request form and offer `read_comment` so a person decision comment reaches the planner within its window.

#### Scenario: Person decision comment reaches fix-plan revision
- **WHEN** `fix_plan` revises the plan of an item that holds a person decision comment on the item
- **THEN** the revision request holds that comment whole or indexed in `comments`, and `read_comment` reads the full comment
