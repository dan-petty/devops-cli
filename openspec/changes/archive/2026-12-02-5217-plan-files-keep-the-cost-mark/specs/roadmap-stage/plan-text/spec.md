## ADDED Requirements

### Requirement: The existing tool section ends with the builds-own sentence
`render_change` SHALL write `This change builds its own tool.` as the last line of `## Existing Tool Considered` of the proposal when `builds_own` is true, and SHALL write no such line when `builds_own` is false.

#### Scenario: A true builds_own ends the section
- **WHEN** `render_change` renders a proposal whose `builds_own` is true
- **THEN** The `## Existing Tool Considered` section of the proposal ends with the line `This change builds its own tool.`

#### Scenario: A false builds_own writes no line
- **WHEN** `render_change` renders a proposal whose `builds_own` is false
- **THEN** The proposal holds no line `This change builds its own tool.`
