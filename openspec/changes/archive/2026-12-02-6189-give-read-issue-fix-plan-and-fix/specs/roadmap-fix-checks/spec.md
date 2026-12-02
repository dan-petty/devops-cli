## ADDED Requirements

### Requirement: Fix-checks item comments
The fix-checks model step SHALL receive the trusted comments of the item in the `#6167` `SectionForm` with `read_comment`, carried across `prepare` and `agent` phases, so an earlier failure reason reaches the model within its window or receives the one-line `read_comment` notice when the section does not fit.

#### Scenario: Failure reason from an earlier attempt reaches fix-checks
- **WHEN** the fix-checks step builds the model input for an item with a failure reason comment, and also when the comments exceed the available room
- **THEN** the input holds `# Comments on the item` when the comments fit, or the one-line `read_comment` notice when they do not, and `read_comment` is offered to the step
