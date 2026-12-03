## ADDED Requirements

### Requirement: Pull requests of the repository of the item

`devops roadmap eval funnel` SHALL take the source of a `cross-referenced` timeline event as a plan pull request or a delivery pull request of an item only when GitHub names the same repository for the source and for the item. The command SHALL send no request for the number of a source of another repository.

#### Scenario: A reference from another repository

- **WHEN** the timeline of an item of `example/app` holds a `cross-referenced` event from pull request 207 of `example/tools`, and `example/app` holds no pull request 207
- **THEN** the command sends no request for number 207 to `example/app`, and the item has no plan pull request and no delivery pull request

#### Scenario: The number of the reference is a pull request of the repository of the item

- **WHEN** the timeline of an item of `example/app` holds a `cross-referenced` event from pull request 207 of `example/tools`, and `example/app` holds a merged pull request 207
- **THEN** the item has no plan pull request and no delivery pull request, and the item takes no date of pull request 207 of `example/app`

#### Scenario: A reference from the repository of the item

- **WHEN** the timeline of an item of `example/app` holds `cross-referenced` events from a plan pull request and a delivery pull request of `example/app`
- **THEN** the item has that plan pull request and that delivery pull request, with the dates that `example/app` gives for them
