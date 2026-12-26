# repository-names Specification

## Purpose
Defines how devops-cli parses a GitHub repository one time and builds each name, label, lock name, Valkey key and telemetry value of that repository from one rule, so that each repository of the roadmap Service has one set of names.

## Requirements

### Requirement: A repository reference parses owner/name one time
`RepoRef` SHALL accept `owner/name` when each part holds only ASCII letters, digits, `-`, `_` and `.`, no part is `.` or `..`, and the owner holds no `.`, SHALL refuse other text with an error that names `owner/name`, and SHALL treat two spellings that differ only in case as one repository with one `key`.

#### Scenario: Two spellings
- **WHEN** `RepoRef("Owner/Repo")` and `RepoRef("owner/repo")` are compared
- **THEN** they are equal, both have the key `owner/repo`, and the first keeps the display `Owner/Repo`

#### Scenario: A name that starts with a dot
- **WHEN** `RepoRef("o/.github")` is made
- **THEN** it is accepted with the key `o/.github`

#### Scenario: Text that is not owner/name
- **WHEN** `RepoRef` gets `o/n/x`, `o.x/n` or `o/..`
- **THEN** it raises a validation error that names `owner/name`

### Requirement: Label values select one repository
The owner and repository label values SHALL each be a Kubernetes label value. A part that is a label value SHALL be the casefolded part with no hash. Another part SHALL get its alphanumeric core, cut to 54 characters, then `-` and 8 hex of the hash of `key`, or the hash alone when no core is left.

#### Scenario: A plain name
- **WHEN** the repository is `Example-Owner/My.Repo_Name`
- **THEN** the label values are `example-owner` and `my.repo_name`

#### Scenario: A name that starts with a dot
- **WHEN** the repository is `o/.github`
- **THEN** the repository label value is `github-` and the first 8 hex characters of the id

### Requirement: Unit names come from their inputs
A unit name SHALL be `devops-cli-<row>-<slug of the name>[-<item>]-<10 hex>`, a DNS label of 63 characters or fewer, where the hash is of `key`, the item and the input key. The same inputs SHALL give the same name for each spelling, and two repositories SHALL give two names.

#### Scenario: Two spellings of one repository
- **WHEN** a unit name is built for `Owner/REPO` and for `owner/repo` with one row, item and input key
- **THEN** the two names are equal

#### Scenario: A long name with the longest row
- **WHEN** a unit name is built for a 40-character name, the row `alternatives` and the item 999999
- **THEN** the slug is cut and the name has 63 characters

### Requirement: Lock names are ConfigMap keys
A lock name SHALL be `<row>-<owner>.<name>[-<item>]`, casefolded, and SHALL be a valid ConfigMap key.

#### Scenario: A lock with an item
- **WHEN** the lock name of the row `refine` and the item 42 is built for `Example-Owner/Devops-CLI`
- **THEN** it is `refine-example-owner.devops-cli-42`

### Requirement: Two patterns find the keys of one repository
A `valkey-roadmap` key of a repository SHALL be `roadmap:v1:<kind>:<key>[:<id>]` and a key of the installation `roadmap:v1:<kind>[:<id>]`. A kind or id that is empty or holds `/` or a glob character SHALL be refused. The two patterns of a repository SHALL find each of its keys and no other key.

#### Scenario: Keys of two repositories and of the installation
- **WHEN** a Valkey server holds keys of two repositories and of the installation
- **THEN** `KEYS` with the two patterns of the first repository returns only the keys of the first repository

#### Scenario: A slash in an id
- **WHEN** a key is built with the id `a/b`
- **THEN** a validation error is raised

### Requirement: service.repos names each repository once
The settings SHALL refuse a `service.repos` entry that is not `owner/name`, and two entries with one `key`, with an error that names `service.repos`. They SHALL keep the GitHub spelling of each entry.

#### Scenario: Two spellings in service.repos
- **WHEN** `service.repos` is `[Owner/Repo, owner/repo]`
- **THEN** the settings do not load, and the error names `service.repos`

#### Scenario: An entry with no owner
- **WHEN** `service.repos` holds `no-owner`
- **THEN** the settings do not load, and the error names `service.repos`

### Requirement: The rows of the roadmap Service are name segments
`ServiceRow` SHALL hold `implement`, `stage`, `refine`, `alternatives`, `intake`, `sweep`, `metrics`, `brain`, `resolve`, `group`, `split`, `watch`, `fix-checks` and `fix-conflict`. Each value SHALL be a name segment of at most 12 characters, and no value SHALL be `repair`.

#### Scenario: Each row fits a name
- **WHEN** a test reads each value of `ServiceRow`
- **THEN** each value has at most 12 characters and `is_name_segment` accepts it

#### Scenario: The planned rows are present
- **WHEN** a test reads the values of `ServiceRow`
- **THEN** they hold `brain`, `resolve`, `group`, `split`, `watch`, `fix-checks` and `fix-conflict`, and not `repair`

### Requirement: A round span names its repository with the VCS attributes
Each `service.row`, `service.step` and `service.item` span of a round SHALL carry `vcs.provider.name`, `vcs.owner.name` and `vcs.repository.name` from the reference of its repository, and SHALL NOT carry `service.repo`.

#### Scenario: A round span names its repository
- **WHEN** `devops roadmap sweep` runs one due row for `Example-Org/App`, and the row works on one item
- **THEN** the span of each step, of the row and of the item holds `vcs.provider.name=github`, `vcs.owner.name=example-org` and `vcs.repository.name=app`, and no `service.repo` attribute

### Requirement: A Service metric names its repository by the casefolded key
The `repo` label of each metric that a devops-cli process exports SHALL be the casefolded `RepoRef` key of the repository. For a `devops_cli_service_*` metric of the webhook router it SHALL be `other` for a repository that `service.repos` does not hold. `ServiceManager` SHALL hold `service.repos` as casefolded keys, and a PromQL query of a project review SHALL select a repository by the casefolded key, so that no metric and no query of a metric has the GitHub spelling of a repository.

#### Scenario: A configured repository keeps one label value
- **WHEN** a `ServiceManager` starts in `src/devops_cli/server/service.py` with `service.repos` holding `Example-Org/Repo1`
- **THEN** the primed `repo` labels hold `example-org/repo1` and no `Example-Org/Repo1`

#### Scenario: A metric for a repository outside service.repos
- **WHEN** the webhook router counts a delivery for a repository that `service.repos` does not hold, with the value of `RepoRef.metric_value` in `src/devops_cli/github/repo_ref.py`
- **THEN** its `repo` label is `other`

#### Scenario: Each metric of a sweep has the casefolded name
- **WHEN** `devops roadmap sweep` runs one good and one failing row for `service.repos` holding `Example-Org/App`
- **THEN** each exported metric with a `repo` label, among them `devops_cli_service_jobs_total` and `devops_cli_roadmap_step_seconds`, has `example-org/app` and no other value

#### Scenario: A project review reads the metrics of a repository with capitals
- **WHEN** `read_catalog` in `src/devops_cli/roadmap/project_review/dispatch.py` reads a Prometheus fact and a Loki fact for `Example-Org/App`
- **THEN** the PromQL query has `repo="example-org/app"`, and the LogQL query keeps `repo=Example-Org/App`, the text of the result line
