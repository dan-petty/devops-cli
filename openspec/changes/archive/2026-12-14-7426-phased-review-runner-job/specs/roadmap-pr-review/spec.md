# roadmap-pr-review Delta Specification

## ADDED Requirements

### Requirement: Review command phase and work options
The `devops roadmap step review` command SHALL accept `--phase prepare`, `--phase agent`, `--phase publish` and `--work <dir>`.

#### Scenario: The review command parses each phase and the work folder
- **WHEN** A test builds the review command with `--pull 12 --head <40-char sha> --phase agent --work <tmp>`.
- **THEN** The parse succeeds, and the options hold phase `agent` and work directory `<tmp>`.

### Requirement: Prepare writes the review input
The `prepare` phase SHALL clone the repository and write the review input under `--work`.

#### Scenario: Prepare fills the work directory
- **WHEN** A test runs the `prepare` phase with a fake clone and an empty temporary work directory.
- **THEN** The work directory holds the review input file, the command exits 0, and it writes one JSON result line.

### Requirement: Agent holds no App key
The `agent` phase SHALL run the review judge and write the verdict under `--work`, and it MUST hold no App key.

#### Scenario: The agent phase runs with no App key
- **WHEN** A test runs the `agent` phase with `DEVOPS_CLI_SERVICE_GITHUB_APP_PRIVATE_KEY` unset and a prepared work directory.
- **THEN** The phase writes the verdict file under the work directory, exits 0, and the judge process environment holds no `DEVOPS_CLI_SERVICE_GITHUB_APP_PRIVATE_KEY`.

### Requirement: Publish writes the verdict
The `publish` phase SHALL read the verdict, write the verdict label and the comment, and push the discard branch when the verdict discards the pull request, and it MUST hold the App key.

#### Scenario: Publish posts the verdict and the branch
- **WHEN** A test runs the `publish` phase with a discard verdict in the work directory and a fake GitHub session.
- **THEN** The session gets one label write, one comment write and one push of the discard branch.

### Requirement: Job args follow the admission policy
The review Job SHALL give each container args that end with `--phase <name> --work /run/roadmap`, with one `--phase` and one `--work`.

#### Scenario: Each container ends with its phase and the run folder
- **WHEN** A test builds the review Job for one due review.
- **THEN** The args of `prepare`, `agent` and `publish` each end with `--phase <container name> --work /run/roadmap`, and hold no other `--phase` or `--work`.

### Requirement: Launcher reads due reviews
The launcher SHALL read the due reviews from `WatchRoundResult.review_due` and create one runner Job for each.

#### Scenario: A due review starts one review Job
- **WHEN** A test runs one watch round with one due review and a fake cluster.
- **THEN** The fake cluster gets one Job create whose args hold `roadmap step review`, `--pull <n>` and `--head <head>`.

### Requirement: Review mode sets confirm and Job creation
The launcher SHALL add `--confirm` only when `roadmap.review.mode` is `on`; it MUST omit it in mode `plan` and create no Job in mode `off`.

#### Scenario: The review mode sets the confirm flag and the Job
- **WHEN** A test runs the launcher for each mode `on`, `plan` and `off` with one due review.
- **THEN** The `on` Job holds `--confirm`, the `plan` Job holds no `--confirm`, and mode `off` makes no Job create.

### Requirement: Job name holds pull and head
The review Job name SHALL hold the pull number and the head SHA, and the launcher MUST treat a 409 for the same head as a started review.

#### Scenario: A repeated create for the same head gets a conflict
- **WHEN** A test creates the review Job twice for the same pull number and head SHA with a fake cluster that keeps the first Job.
- **THEN** The Job name holds `12` and the 40 characters of the head SHA, its length is at most 63 characters, and the second create reports the review as started.

### Requirement: Job clone and credential isolation
The review Job SHALL get the clone of the pull request repository and the App credential of that one repository through `require_runner`.

#### Scenario: The Job gets one repository clone and credential
- **WHEN** A test builds the review Job for a pull request whose discard branch is on one repository.
- **THEN** The Job clone names the pull request repository, `prepare` and `publish` read `DEVOPS_CLI_SERVICE_GITHUB_APP_PRIVATE_KEY`, `agent` reads `DEVOPS_CLI_AI_API_KEY`, and `prepare` and `publish` read no `DEVOPS_CLI_AI_API_KEY`.

### Requirement: Stop outside a runner
The review step MUST exit 1 with a JSON result line that names the stop of `require_runner` when no runner environment holds it.

#### Scenario: A run outside a runner stops
- **WHEN** A test runs `devops roadmap step review --pull 12 --head <40-char sha> --confirm` with no runner environment.
- **THEN** The command exits 1, and its JSON result line holds the stop that `require_runner` gives.

### Requirement: Plan mode ledger guard
In mode `plan`, the launcher SHALL record the head of each started review in the watch row, and it MUST start no second Job for a head that the row holds.

#### Scenario: A judged head starts one review in plan mode
- **WHEN** A test runs two watch rounds on the same head in mode `plan`, and the fake cluster deletes the first Job between the rounds.
- **THEN** The fake cluster gets one create call, and a third round on a new head gets a second create call.
