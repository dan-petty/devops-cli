# Spec Delta

## ADDED Requirements

### Requirement: The implement round gives a planned bug item an effort
The implement round SHALL give an effort to each open item with `type/bug`, no effort, a recorded plan pull request and a `stage.size` record of at least one task, when the item is Ready or Planned. It SHALL find the items in the listing of the round. It SHALL write the effort after its Status sweep, and before it waits for a Job or plans. Each other item with no effort SHALL keep none.

#### Scenario: An alert item from refine to its Job
- **WHEN** an item holds `type/bug` and a priority and no effort, refine sets it Ready, and the stage job pushes its plan of 2 tasks
- **THEN** the next round writes `effort/low` and creates one implement Job for the item, before and after a person merges the plan

#### Scenario: A round that waits for a Job
- **WHEN** an implement Job of the repository runs, and a Planned bug item has no effort and a plan of 7 tasks
- **THEN** the round creates no Job and writes `effort/medium`

#### Scenario: An item with no measured plan
- **WHEN** an item with no effort has no `stage.size` record, has a record of no task, is no bug, is Blocked, or has no recorded plan pull request
- **THEN** the round writes no effort

#### Scenario: A plan by hand after a rejected plan
- **WHEN** a person rejects the plan of the Service, and then merges a plan by hand, so the Planned item keeps `stage.size` and holds no recorded plan pull request
- **THEN** the round writes no effort

### Requirement: The number of tasks of a plan gives its effort
At most 5 tasks in `stage.size` SHALL give the effort `Low`, 6 to 20 tasks SHALL give `Medium`, and more than 20 tasks SHALL give `High`.

#### Scenario: Items that are planned already
- **WHEN** a round starts with five Planned bug items with no effort whose plans have 1, 5, 6, 20 and 21 tasks
- **THEN** the round gives them `Low`, `Low`, `Medium`, `Medium` and `High`, and the next round writes no effort

#### Scenario: A plan with more than 20 tasks
- **WHEN** a Staged bug item has no effort and a plan of 25 tasks
- **THEN** the round writes `effort/high` and creates no Job for the item

### Requirement: The effort write keeps the effort of a person
The implement round SHALL write no effort to an item that holds one. It SHALL read the issue again before the write, and leave an item that holds an effort now or that closed. A write that fails SHALL NOT stop the other items, and it SHALL fail the row at its end. A rate limit SHALL stop the pass. `devops roadmap implement --plan`, `--why` and `--item`, and `devops roadmap explain` SHALL write no effort.

#### Scenario: An item with an effort
- **WHEN** a Planned bug item holds `effort/high` and has a plan of 2 tasks
- **THEN** the item keeps `effort/high`, and the round sends no effort write

#### Scenario: A person changes an item after the listing
- **WHEN** a person sets `effort/high` on one item and closes a second item after the round read its listing
- **THEN** the round writes no effort to these two items, writes the effort of a third item, and does not fail

#### Scenario: One write fails
- **WHEN** the effort write of one item fails with an HTTP error
- **THEN** the round writes the effort of the other item and creates its Job, and the row fails with the number of the first item

#### Scenario: A rate limit
- **WHEN** the first effort write gets a rate limit
- **THEN** the round raises the rate limit error and writes no other effort

#### Scenario: The plan of the command
- **WHEN** `plan_implement` runs with `why`, and again with `item_number`, for a Staged bug item with no effort
- **THEN** the store gets no write
