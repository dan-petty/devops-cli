# Spec Delta

## MODIFIED Requirements

### Requirement: The Service sets the Status from the job record
One function SHALL derive the Status of an item, in this order: New while it waits for refine, In Review while its pull request is ready, In Progress while a Job or a pull request works on it, Blocked while the record holds `implement.stopped`, Planned when its plan is on the default branch, else Ready. The sweep of the rows `implement`, `stage` and `watch` SHALL write it for no item that is New, Blocked or closed. Only a clear rule of the row `implement` SHALL end Blocked.

#### Scenario: A round from staging to a closed issue
- **WHEN** an item is staged, its plan is merged, a Job is made for it, the Job marks its pull request ready, and the issue closes
- **THEN** its label is `status/ready`, then `status/planned`, then `status/in-progress`, then `status/in-review` (set by the Job), and then none

#### Scenario: A drift
- **WHEN** an item holds `status/ready` that a job wrote and its plan is on the default branch
- **THEN** the next round of the row `implement` or `stage` replaces the label with `status/planned`

#### Scenario: A plan pull request that merged
- **WHEN** the row `watch` reads the recorded stage pull request of a Ready item and it is merged
- **THEN** the item is Planned

#### Scenario: A stop on a Ready item
- **WHEN** an item holds `status/ready` that a job wrote and its record holds `implement.stopped`
- **THEN** the next sweep replaces the label with `status/blocked`

#### Scenario: An item in another Status
- **WHEN** an item is New or Blocked, or it is In Progress or In Review and holds an owner, a Job or an open pull request
- **THEN** no sweep changes its label

#### Scenario: The order of the facts
- **WHEN** the facts say that the item waits for refine and that its pull request is ready for review, or that its pull request is ready for review and a Job holds it, or that its pull request is open and a stop is on record
- **THEN** the derived Status is New, In Review and In Progress, in that order

## ADDED Requirements

### Requirement: The plan draft of a staged item is no work on the item
The Status sweep SHALL NOT count the recorded plan pull request of a Ready or Planned item as a pull request that works on the item. It SHALL count each other open pull request whose branch names the item.

#### Scenario: A staged item next to an item in review
- **WHEN** a Ready bug item has an open plan draft, a second item with no owner holds In Review with an open pull request, and an implement round runs
- **THEN** the round creates one implement Job for the first item, and the second item keeps In Review

#### Scenario: A pull request that a person opened by hand
- **WHEN** a sweep reads an item in In Review with an open pull request, and a Ready item and a Planned item that each have an open pull request other than their recorded plan
- **THEN** the sweep sets the Ready item and the Planned item to In Progress

#### Scenario: A plan draft that is recorded after the listing
- **WHEN** the stage job opens and records the plan draft after the sweep listed the item and before the sweep reads the open pull requests
- **THEN** the item keeps its Status
