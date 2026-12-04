## MODIFIED Requirements

### Requirement: The Service sets the Status from the job record
One function SHALL derive the Status of an item, in this order: New while it waits for refine, In Review while its pull request is ready, In Progress while a Job holds it or its pull request is open, Blocked while the record holds `implement.stopped`, Planned when its plan is on the default branch, else Ready. The sweep of the rows `implement`, `stage` and `watch` SHALL write it only for an open item that holds Ready or Planned. Only a clear rule of the row `implement` SHALL end Blocked.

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
- **WHEN** an item is New, In Progress, In Review or Blocked
- **THEN** no sweep changes its label

#### Scenario: The order of the facts
- **WHEN** the facts say that the item waits for refine and that its pull request is ready for review, or that its pull request is ready for review and a Job holds it, or that its pull request is open and a stop is on record
- **THEN** the derived Status is New, In Review and In Progress, in that order

### Requirement: The package declares the workflow labels
The package SHALL declare each label that the roadmap code reads or writes, with its color and description. `.github/labels.yml` SHALL hold only the labels of its repository. A reader of the file SHALL get the workflow labels first, then each file label that no workflow label names. Each label color SHALL be a design token color.

#### Scenario: Every written label is declared
- **WHEN** a test collects the field labels, the type labels, `source/agent` and `verdict/fix-implementation` from the constants
- **THEN** the package list holds each of them

#### Scenario: The labels file holds no workflow label
- **WHEN** a test reads `.github/labels.yml` of devops-cli
- **THEN** it holds no `type/`, `status/`, `priority/`, `value/`, `effort/`, `owner/`, `review/`, `plan/`, `verdict/` or `source/` label

#### Scenario: A file label that names a workflow label
- **WHEN** a labels file holds `scope/cli` and `status/new` with the color `FFFFFF`
- **THEN** the reader gives the workflow labels, then `scope/cli`, and `status/new` keeps the color of the package
