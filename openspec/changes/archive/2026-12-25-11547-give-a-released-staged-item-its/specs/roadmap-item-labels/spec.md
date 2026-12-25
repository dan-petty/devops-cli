# Spec Delta

## MODIFIED Requirements

### Requirement: The plan draft of a staged item is no work on the item
The Status sweep SHALL NOT count the recorded plan pull request of an Item that waits for its implement Job as a pull request that works on the Item. The recorded plan draft SHALL count as work on an Item in In Review, and on an Item whose record names that pull request as `implement.pr`. Each other open pull request whose branch names the Item SHALL count as work.

#### Scenario: A staged item next to an item in review
- **WHEN** a Ready bug item has an open plan draft, a second item with no owner holds In Review with an open pull request, and an implement round runs
- **THEN** the round creates one implement Job for the first item, and the second item keeps In Review

#### Scenario: A pull request that a person opened by hand
- **WHEN** a sweep reads an item in In Review with an open pull request, and a Ready item and a Planned item that each have an open pull request other than their recorded plan
- **THEN** the sweep sets the Ready item and the Planned item to In Progress

#### Scenario: A plan draft that is recorded after the listing
- **WHEN** the stage job opens and records the plan draft after the sweep listed the item and before the sweep reads the open pull requests
- **THEN** the item keeps its Status

#### Scenario: A sweep of a stuck item in In Progress
- **WHEN** a sweep reads an open item in In Progress with no owner, no running Job, its Status equal to the Status that the job record holds, and its only open pull request is its recorded plan draft
- **THEN** the sweep writes `status/ready`, or `status/planned` when its change folder is on the default branch

#### Scenario: A staged item in In Review
- **WHEN** a sweep reads an open item in In Review with no owner, no running Job and no open pull request other than its recorded plan draft
- **THEN** the sweep writes nothing and the item keeps In Review

#### Scenario: A plan draft that is also the delivery pull request
- **WHEN** a sweep reads an open item in In Progress whose record names its only open pull request as both `stage.pr` and `implement.pr`
- **THEN** the sweep writes nothing and the item keeps In Progress

## ADDED Requirements

### Requirement: One work rule serves the Status sweep and the claim release
The Status sweep and `devops roadmap release` SHALL call one function, `status_sync.work_is_open`, to decide whether an open pull request works on an Item. The sweep SHALL derive the facts of each Item that it owns with it, and the release SHALL use it for the open pull request fact of `released_facts`.

#### Scenario: The release and the sweep give one answer for a staged item
- **WHEN** a test calls `released_facts` for an open Item in In Progress whose record names its only open pull request as its plan draft, and then runs `sync_statuses` over that Item after the release
- **THEN** the facts of `released_facts` hold `pull_open` false, and the sweep writes the same Status that the release wrote
