# Spec Delta

## ADDED Requirements

### Requirement: An update_issue action keeps the old body
When the publish step applies an `update_issue` action to an issue, it SHALL keep the existing body text and SHALL write the action text in a marked section after it, between one start marker and one end marker.

#### Scenario: An issue has a body and the action has new text
- **WHEN** the publish step applies an `update_issue` action with the body `new text` to an issue whose body is `old body`
- **THEN** the issue body holds `old body` before the start marker and the text `new text` between the start marker and the end marker

### Requirement: A rerun adds no second section
When the publish step applies the same `update_issue` action again, it SHALL replace the text between the start marker and the end marker in place and SHALL NOT add a second section.

#### Scenario: The same action runs two times
- **WHEN** the publish step applies the same `update_issue` action two times to the same issue
- **THEN** the issue body holds one start marker and one end marker, and the body after the second run equals the body after the first run

### Requirement: Changed text replaces only the marked section
When an `update_issue` action writes new text to an issue that already holds a marked section, the publish step SHALL replace only the text between the start marker and the end marker.

#### Scenario: A rerun has different action text
- **WHEN** the publish step applies an `update_issue` action with new text to an issue that already holds a marked section
- **THEN** the old body and the text outside the markers stay the same, and the text between the markers is only the new text
