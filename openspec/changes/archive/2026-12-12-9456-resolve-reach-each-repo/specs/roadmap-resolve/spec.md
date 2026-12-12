## MODIFIED Requirements

### Requirement: Resolve fans out over the repositories of the Service
When `--repo`, `--source` and `--item` are all absent, `devops roadmap resolve` SHALL run for each repository of `service.repos` and SHALL take at most `--limit` items over all repositories, with `roadmap.resolve.limit` in place of an absent `--limit`. When `service.repos` is empty, the command SHALL exit 0 with a message and SHALL send no request. `--item` SHALL name an item of one repository: the repository of `--repo`, else the origin of the working folder.

#### Scenario: Two repositories with a fake store and a fake clone
- **WHEN** `devops roadmap resolve --plan --limit 2` runs with no `--repo` and no `--source`, in a folder that is not a git checkout, with two repositories in `service.repos`, a fake store and a fake clone
- **THEN** the run reads both repositories, takes at most 2 items in total, and prints the plan of each repository under its own heading

#### Scenario: An item number names one repository
- **WHEN** `devops roadmap resolve --plan --item 3` runs with no `--repo`, in a checkout whose origin is one repository of `service.repos`, with two repositories in `service.repos`
- **THEN** the run reads that repository only

#### Scenario: An empty repository list
- **WHEN** `devops roadmap resolve --plan` runs with an empty `service.repos` and a fake HTTP client
- **THEN** the command exits 0, prints the message that names no repository, and the fake HTTP client records no request

## ADDED Requirements

### Requirement: Resolve divides the limit over the repositories
A run over the repositories of `service.repos` SHALL read them from a start that moves one place for each period of 4 hours, and each repository SHALL take at most its share of what remains of the limit: the remainder divided by the number of repositories left, rounded up. A repository that takes fewer items than its share SHALL leave the rest to the repositories after it.

#### Scenario: A repository with many eligible items leaves room
- **WHEN** `devops roadmap resolve --plan --limit 5` runs with two repositories in `service.repos` that hold 5 eligible items each
- **THEN** the first repository of the run takes 3 items, the second takes 2, and the run prints both under their own headings

#### Scenario: Plan runs in turn reach each repository
- **WHEN** `devops roadmap resolve --plan --limit 1` runs 3 times, one period of 4 hours apart, with 3 repositories in `service.repos` that hold 3 eligible items each
- **THEN** each of the 3 repositories is the first one that a run reads

### Requirement: A plan run sends an unchanged item again
A plan run SHALL write no mark, so it SHALL send an item whose inputs did not change to the model again when a later run reaches that item. The input hash of a run in mode `on` SHALL stop that repeat.

#### Scenario: Two plan runs over unchanged items
- **WHEN** `devops roadmap resolve --plan --limit 1` runs twice with one repository that holds one eligible item whose inputs do not change
- **THEN** the store records no write, and both runs send that item to the model
