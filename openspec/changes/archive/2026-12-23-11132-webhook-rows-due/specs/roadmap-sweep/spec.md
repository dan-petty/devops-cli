## ADDED Requirements

### Requirement: The router gives the event of a delivery to its sweep
The roadmap consumer SHALL create a `roadmap-sweep` Workflow with the parameters `repo`, `lock` and `event`. The value of `event` SHALL be a name of `SWEEP_EVENTS` or an empty text. `SWEEP_EVENTS` SHALL hold one name for each webhook key that a row of the sweep declares. The Workflow SHALL hold no text of the payload and no delivery id. The WorkflowTemplate SHALL give the event to the container as the variable `ROADMAP_SWEEP_EVENT`, and SHALL NOT put it in an argument, a script or an expression.

#### Scenario: A label with a chosen name
- **WHEN** a signed `issues` `labeled` delivery names the label `label-from-outside`
- **THEN** the parameter `event` of the Workflow is `issues.labeled`, and no field of the Workflow holds `label-from-outside`

#### Scenario: An action that no row declares
- **WHEN** a signed `check_suite` `completed` delivery arrives
- **THEN** the parameter `event` of the Workflow is empty

### Requirement: A sweep runs the rows of its event first
A sweep with an event SHALL give the key of the event to each row that declares it, also when the interval of the row did not end. It SHALL run these rows before the other rows. It SHALL give each other row the poll key, so the event makes no other row due. A sweep with no event SHALL give each row the poll key.

#### Scenario: Each row is fresh
- **WHEN** each row is fresh by its interval, and the sweep of a signed `issues` `labeled` delivery runs
- **THEN** the sweep runs `refine`, `stage`, `implement` and `inherit`, and no other row

#### Scenario: Each row is due
- **WHEN** no row has a last success, and the sweep of a trusted reply runs
- **THEN** `refine` runs before each other row

### Requirement: The sweep of an event waits a bounded time for the lock
A sweep with an event SHALL wait at most 300 s for the lock of its repository, and this time SHALL be at most half of the `activeDeadlineSeconds` of the WorkflowTemplate. When the time ends, the sweep SHALL write one warning that names the event and the repository, and SHALL end with status 0. A sweep with no event SHALL NOT wait.

#### Scenario: The other sweep ends
- **WHEN** another sweep holds the lock when the sweep of an event starts, and frees it before 300 s end
- **THEN** the rows of the event run

#### Scenario: The other sweep does not end
- **WHEN** another sweep holds the lock for more than 300 s
- **THEN** no row runs, one warning names the event and the repository, and the command ends with status 0

### Requirement: One webhook sweep of a repository has a pod
The WorkflowTemplate `roadmap-sweep` SHALL set a workflow mutex whose name for a webhook sweep is `sweep-<owner>.<name>`, casefolded, as ADR 0022 (section 4) gives it. The parameter `lock` SHALL hold `<owner>.<name>`. A delivery SHALL create no Workflow when a sweep of its repository with the same event has no start time. A delivery with no event SHALL join each sweep of its repository that has no start time.

#### Scenario: The name of the mutex
- **WHEN** a signed delivery of `Example/Roadmap` creates a sweep
- **THEN** the name of its mutex is `sweep-example.roadmap`

#### Scenario: A burst of one event
- **WHEN** one sweep of `issues.labeled` runs, and 49 more signed `issues` `labeled` deliveries of the repository arrive
- **THEN** the cluster holds two sweeps, and one of them has no pod

### Requirement: The name of a sweep identifies its delivery
The name of a sweep with an event SHALL come from the repository, the event and the delivery id. The name of a sweep with no event SHALL come from the repository and the 5-minute tick. Each name SHALL be a valid Kubernetes name of at most 63 characters.

#### Scenario: Two events in one tick
- **WHEN** an `issues` `labeled` delivery and an `issues` `closed` delivery of one repository arrive in one tick
- **THEN** each one has a Workflow of its own

#### Scenario: A repeated delivery
- **WHEN** a delivery of `issues` `labeled` arrives again with the same delivery id
- **THEN** the create gets HTTP 409, and no second Workflow exists

### Requirement: Only a repository of the Service gets a webhook sweep
The roadmap consumer SHALL create no sweep for a repository that is not in `service.repos`.

#### Scenario: A repository of another list
- **WHEN** a signed `issues` `labeled` delivery names a repository that the Service manages and that is not in `service.repos`
- **THEN** the Service answers 202 and creates no Workflow

### Requirement: A sweep runs without a known event
A Workflow with no parameter `event` SHALL run a sweep with no event. A sweep that gets a name that `SWEEP_EVENTS` does not hold SHALL write a warning that names the event, and SHALL run as a sweep with no event.

#### Scenario: A Workflow with no event
- **WHEN** a Workflow holds the parameter `repo` only
- **THEN** the sweep runs the rows that are due by their interval, and the command ends with status 0

#### Scenario: A name that the list does not hold
- **WHEN** the variable `ROADMAP_SWEEP_EVENT` holds a name that `SWEEP_EVENTS` does not hold
- **THEN** the sweep runs the rows that are due by their interval, and a warning names the event

### Requirement: A webhook alone starts no suspended row
A webhook event SHALL be no new input for a row. The sweep of a trusted comment SHALL start a suspended row that declares its key, because a comment of a person is new input (`roadmap-service-limits`). The sweep of each other event SHALL leave a suspended row suspended until its retry time, because an account with no write access can cause a close or a label. The next requirement gives the exception of the row `intake`.

#### Scenario: A trusted comment
- **WHEN** the row `implement` is suspended, a scheduled sweep runs, and then a person comments `implement: retry` and the sweep of that comment runs
- **THEN** the scheduled sweep does not start `implement`, and the sweep of the comment starts it

#### Scenario: The row still fails after the comment
- **WHEN** the sweep of a trusted comment starts a suspended row, and the row fails in that sweep and in each scheduled sweep after it
- **THEN** the row runs for its limit of failed rounds and then does not run

#### Scenario: A close, a label or a release
- **WHEN** a row other than `intake` is suspended, and a signed `pull_request` `closed`, `issues` `closed`, `issues` `labeled` or `release` `published` delivery makes it due
- **THEN** the sweep of the event does not start that row, and runs the other rows of the event

### Requirement: The maintenance pause names the event that it stops
During the maintenance pause, the router SHALL still create the sweep of an event. That sweep SHALL run no row, SHALL print one line that names the event, and SHALL end with status 0. The rows of the event SHALL then run at their interval.

#### Scenario: A retry comment during the pause
- **WHEN** the maintenance pause is in force, and the sweep of a trusted `implement: retry` comment runs
- **THEN** no row runs, the output names the event `issue_comment.retry`, and the command ends with status 0

### Requirement: A changed issue is new input for the intake row
The due rule of the row `intake` reads the issue changes since the last success of the row. A close, a reopen or a label change by an account other than the Service SHALL be new input for `intake`, in the sweep of an event as in a scheduled sweep. No other row SHALL have a due rule.

#### Scenario: A close and a suspended intake row
- **WHEN** the row `intake` is suspended, an account with no write access closes its own issue, and the sweep of that `issues` `closed` delivery runs
- **THEN** the sweep runs `intake`, `implement`, `stage` and `cleanup`
