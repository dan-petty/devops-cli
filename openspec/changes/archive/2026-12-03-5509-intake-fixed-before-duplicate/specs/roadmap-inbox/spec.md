## ADDED Requirements

### Requirement: The inbox lists each flagged item after its hold
`devops roadmap inbox` SHALL list, in the class `duplicate_flag`, each open item that holds the flag `intake.duplicate_of` older than 7 days and holds no staged plan. The line SHALL ask an agent to review the flag, and the class SHALL not be a counted class of the inbox gauge.

#### Scenario: The hold ended
- **WHEN** an open item holds a flag of 7 days and no plan
- **THEN** the inbox lists one line of the class `duplicate_flag` for the item

#### Scenario: The hold goes on
- **WHEN** an open item holds a flag of 6 days
- **THEN** the inbox lists no line for the item
