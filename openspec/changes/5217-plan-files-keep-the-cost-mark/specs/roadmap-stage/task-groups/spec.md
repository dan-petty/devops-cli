## ADDED Requirements

### Requirement: A created path line holds its estimate
`group_text` SHALL write one `New lines:` line under the files line of a group that creates a path, with each created path in a code span and its `creates_lines` value. A group that creates no path SHALL hold no `New lines:` line.

#### Scenario: A group with a created path
- **WHEN** `group_text` renders a group that creates one path with an estimate of 40 lines
- **THEN** The group holds one `New lines:` line under its files line, with that path in a code span and the value 40

#### Scenario: A group that creates no path
- **WHEN** `group_text` renders a group whose `creates` is empty
- **THEN** The group holds no `New lines:` line
