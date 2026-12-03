## ADDED Requirements

### Requirement: Pull requests of the repository of the item

`devops roadmap eval funnel` SHALL take the source of a `cross-referenced` timeline event as no plan pull request and no delivery pull request of an item when GitHub names one repository for the source and another repository for the item. The command SHALL send no request for the number of a source of another repository. The command SHALL compare the two names that GitHub gives, not the name that the caller gives. The command SHALL compare a source that names no repository by its number only.

#### Scenario: A reference from another repository

- **WHEN** the timeline of an item of `example/app` holds a `cross-referenced` event from pull request 207 of `example/tools`, and `example/app` holds no pull request 207
- **THEN** the command sends no request for number 207 to `example/app`, and the item has no plan pull request and no delivery pull request

#### Scenario: The number of the reference is a pull request of the repository of the item

- **WHEN** the timeline of an item of `example/app` holds a `cross-referenced` event from pull request 207 of `example/tools`, and `example/app` holds a merged pull request 207
- **THEN** the item has no plan pull request and no delivery pull request, and the item takes no date of pull request 207 of `example/app`

#### Scenario: A reference from the repository of the item

- **WHEN** the timeline of an item of `example/app` holds `cross-referenced` events from a plan pull request and a delivery pull request of `example/app`
- **THEN** the item has that plan pull request and that delivery pull request, with the dates that `example/app` gives for them

#### Scenario: The caller uses the name from before a rename

- **WHEN** the caller names the repository `example/old-app`, GitHub answers with the data of `example/app`, and the timeline of an item holds `cross-referenced` events from a plan pull request of `example/app` and from a pull request of `example/tools`
- **THEN** the item has that plan pull request, and the command sends no request for the number of the pull request of `example/tools`

#### Scenario: A source that names no repository

- **WHEN** the timeline of an item holds a `cross-referenced` event from a plan pull request, and the source of the event names no repository
- **THEN** the item has that plan pull request
