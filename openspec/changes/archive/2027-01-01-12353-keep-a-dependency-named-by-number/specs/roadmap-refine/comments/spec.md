# Spec Delta

## MODIFIED Requirements

### Requirement: A refine comment is one event line
A refine comment SHALL name the next step and the parts of the refine section that hold it. It SHALL hold no content line of the section, no commit and no Status sentence.

#### Scenario: The section and the comment of one result
- **WHEN** the test builds the section and the comment of one result for each next step
- **THEN** no content line of the section and no commit is in the comment, the comment names the section `Proposed design`, and each part that it names is a heading of the section

#### Scenario: An open dependency
- **WHEN** a round finds an open dependency and no open question
- **THEN** the comment is `Next step: the open items close, or a person edits the body. A reply removes only a dependency that the body does not name. See Dependencies in the section Proposed design of the body.`
