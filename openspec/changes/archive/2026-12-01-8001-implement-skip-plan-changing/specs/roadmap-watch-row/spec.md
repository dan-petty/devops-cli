## ADDED Requirements

### Requirement: The watch row reads an item again before it marks its plan ready
Right before it marks a plan draft ready, the watch row SHALL read the item from GitHub again. It SHALL leave the draft, and record no `stage.ready`, when a runner Job that no round reported holds the item or `stage.job` checks it out.

#### Scenario: A Job takes the item after the row read the items
- **WHEN** a green plan draft is ready by its checks, and an implement Job or a stage Job takes its item after the row read the items
- **THEN** the row sends no `gh pr ready` and records no `stage.ready`
