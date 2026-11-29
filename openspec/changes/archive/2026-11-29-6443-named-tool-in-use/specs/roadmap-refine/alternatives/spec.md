## ADDED Requirements

### Requirement: Refine skips the covers question when the item names the tool
`covers_question` SHALL use the shared `item_names_tool` helper and return `None` when the item's title or person text names the tool URL or block `tool_name` of a recorded `covers` check, while continuing to return the adopt-or-keep question when the item does not name the tool.

#### Scenario: Recorded covers check matches item tool name
- **WHEN** `covers_question` checks a `covers` record whose `tool` URL or block `Tool:` name appears in the item title or person text
- **THEN** `covers_question` returns `None`
