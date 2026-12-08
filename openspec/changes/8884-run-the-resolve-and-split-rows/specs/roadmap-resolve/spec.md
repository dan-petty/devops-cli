# Spec Delta

## MODIFIED Requirements

### Requirement: Resolve command options and modes
The CLI SHALL provide `devops roadmap resolve` supporting `--item`, `--limit`, `--plan`, `--dry-run`, `--source` and `--repo`; `--dry-run` SHALL send zero GitHub requests and write zero records, `--plan` SHALL answer the questions and make zero writes to issues, comments, labels, or job records, and `--source` SHALL name the checkout whose HEAD the answer step reads, which a run makes for itself when it is absent.

#### Scenario: Help, dry-run, and plan modes
- **WHEN** `devops roadmap resolve --help`, `devops roadmap resolve --dry-run --limit 1`, and `devops roadmap resolve --plan --item <n> --source <checkout>` run against fakes
- **THEN** `--help` lists `--item`, `--limit`, `--plan`, `--dry-run`, `--source` and `--repo` and exits 0, `--dry-run` sends 0 requests, and `--plan` records 0 writes while printing the item and question class.

## ADDED Requirements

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

### Requirement: Resolve reads a shallow clone of a repository that has an eligible item
When `--source` is absent, `devops roadmap resolve` SHALL clone each repository that has an eligible item with `git clone --depth 1` in the temporary folder and SHALL read the sources of its answers there. When `--source` is given, the run SHALL read that checkout and SHALL make no clone.

#### Scenario: One of two repositories has an eligible item
- **WHEN** `devops roadmap resolve --plan` runs with two repositories in `service.repos`, one eligible item and a fake clone
- **THEN** the fake clone records one call with `--depth 1` for the repository that has the eligible item, the run reads the sources of that clone, and it clones no repository that holds no eligible item

#### Scenario: A clone leaves no folder
- **WHEN** a run that cloned a repository ends
- **THEN** the folder of the clone no longer exists

#### Scenario: An explicit source
- **WHEN** `devops roadmap resolve --plan --source <checkout>` runs with a fake clone
- **THEN** the run reads the checkout and the fake clone records no call
