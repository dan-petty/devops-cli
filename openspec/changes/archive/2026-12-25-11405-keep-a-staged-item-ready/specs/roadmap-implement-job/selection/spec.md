# Spec Delta

## ADDED Requirements

### Requirement: The Status sweep leaves an item that waits for its Job
The Status sweep of an implement round SHALL NOT move a Ready or Planned item because a pull request of the item is open. It SHALL keep the Status of an unowned item in In Progress or In Review while a pull request of the item is open, and SHALL set such an item to Planned or Ready when no pull request is open and no Job holds it.

#### Scenario: A staged item next to an item in review
- **WHEN** a Ready bug item has an open plan draft, a second item with no owner holds In Review with an open pull request, and an implement round runs
- **THEN** the round creates one implement Job for the first item, and the second item keeps In Review

#### Scenario: A planned item with an open pull request
- **WHEN** a sweep reads an item in In Review and a Planned item, and each has an open pull request
- **THEN** the sweep writes no Status

#### Scenario: A delivery item with no pull request
- **WHEN** an unowned item holds In Progress or In Review, no Job holds it and no pull request of the item is open
- **THEN** the sweep sets Planned when its plan is merged, and Ready otherwise
