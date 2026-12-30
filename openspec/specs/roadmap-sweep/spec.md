# roadmap-sweep Specification

## Purpose

How a webhook delivery starts a sweep that runs the rows of its event, how one run of `devops roadmap sweep` or `devops roadmap metrics` treats a failed part, and which clone of a repository the sweep, the metrics job and the cleanup of an absent repository use.

## Requirements

### Requirement: A failed part does not stop the other parts of a run
`devops roadmap sweep` SHALL log the error of a failed row with the row and its repository, and SHALL then run the other due rows of each repository. It SHALL do the same for a repository that it cannot open. `devops roadmap metrics` SHALL do the same for each status page and for the metrics of each repository. A run with a failed part SHALL name each failed part and end with status 1, or with status 75 when only a transient fault failed a sweep.

#### Scenario: One row of the first repository fails
- **WHEN** a sweep has two repositories with three due rows each, and the second row of the first repository raises an error
- **THEN** the other five rows run, the log names the failed row and its repository, and the command ends with status 1

#### Scenario: The GitHub status page does not answer
- **WHEN** the read of the GitHub status page fails in `devops roadmap metrics`
- **THEN** the run reads the Cloudflare page and collects the metrics of each repository, and the command ends with status 1

### Requirement: A sweep that only a transient fault failed is tried again
`devops roadmap sweep` SHALL end with status 75 when each error of each failed part is an `is_transient_fault`, such as a GitHub answer of HTTP 503 that stays after the retries, so the WorkflowTemplate `roadmap-sweep` runs it again. The other due rows SHALL still run first. A sweep with one part that failed for another reason, or that lost its lock, SHALL end with status 1. `devops roadmap metrics` SHALL keep status 1.

#### Scenario: GitHub answers one repository with 503
- **WHEN** a sweep has two repositories, and GitHub answers each request for the first one with HTTP 503
- **THEN** each due row of both repositories starts, and the command ends with status 75

#### Scenario: One row has a defect
- **WHEN** GitHub answers the first repository with HTTP 503, and a row of the second repository raises a `ValueError`
- **THEN** the command ends with status 1

### Requirement: Two errors end a run at once
This requirement applies to `devops roadmap sweep` and `devops roadmap metrics`. When a part ends because GitHub refuses the identity, the run SHALL start no other part. When a part ends with `SharedStateUnavailableError`, the run SHALL start no other part and SHALL end with status 75. That is also true when a `RoadmapRunError` holds that error.

#### Scenario: Valkey does not answer in a row
- **WHEN** a row of the first repository raises `SharedStateUnavailableError` inside `run_due_jobs`
- **THEN** no other row of the sweep starts, and the command ends with status 75

#### Scenario: GitHub refuses the identity
- **WHEN** a row raises `GitHubUnauthenticatedError`
- **THEN** no other row of the sweep starts, and the command ends with status 1

### Requirement: The log names the part that ended a run
When one of these two errors ends a run, the log SHALL name the part that ended it and the repository of that part.

#### Scenario: A row ends the sweep
- **WHEN** the row `implement` of a repository raises `GitHubUnauthenticatedError`
- **THEN** one log line names the row `implement` and that repository, before the command ends

### Requirement: The metrics job does not record these two errors as a failed read
The read of the inbox, the read of the traffic and the read of the item ages of a repository SHALL raise each `GitHubUnauthenticatedError` and `SharedStateUnavailableError` that they get. They SHALL NOT log one of these errors as a failed read and go on.

#### Scenario: Valkey does not answer in the metrics of a repository
- **WHEN** the read of the inbox, of the traffic or of the item ages of the first repository raises `SharedStateUnavailableError`
- **THEN** the metrics of no other repository start, and `devops roadmap metrics` ends with status 75

### Requirement: A row does not record these two errors as a failed item
A row that writes its items through `write_each`, and the row `open`, SHALL end at once when GitHub refuses the identity. They SHALL also end at once with `SharedStateUnavailableError`. Such a row SHALL NOT record the error as the failure of one item.

#### Scenario: Valkey does not answer in the write of one item
- **WHEN** the Status sync of a row has two items to write, and the record lock gets no answer in the first write
- **THEN** the second item gets no write, no other row of the sweep starts, and the command ends with status 75

### Requirement: One clone of a repository serves the sweep, the metrics job and the cleanup
`ensure_checkout`, `devops roadmap metrics` and `cleanup_absent_repositories` SHALL get the clone folder of a repository from `repo_clone_path`: `roadmap/<owner>/<name>/clone` in the data folder, with the owner and the name in lower case.

#### Scenario: The metrics after a sweep
- **WHEN** a sweep clones `Example/Roadmap`, which has two release tags, and `devops roadmap metrics` then runs on the same data folder
- **THEN** `devops_cli_project_commits` has one point for each of the two tags

#### Scenario: The cleanup after a sweep
- **WHEN** a sweep cloned `Example/Roadmap`, and `cleanup_absent_repositories` finds that repository absent for 8 days
- **THEN** it deletes the clone that the sweep made, and keeps the clone of each other repository

### Requirement: The metrics job writes no ref of the shared clone
`devops roadmap metrics` SHALL run no `git fetch` in the clone of a repository, because a sweep can fetch in that clone at the same time. The check for items that wait behind the stage or implement limit SHALL read the branches that the last fetch left in the clone.

#### Scenario: The branches moved since the sweep
- **WHEN** a Staged item and a Ready item are due, `main` and the staged branch moved on `origin` since the sweep, and `devops roadmap metrics` runs
- **THEN** `devops_cli_roadmap_stalled_items` has its points, and each ref of the clone is as the sweep left it

### Requirement: Metrics with no clone fail
The metrics of a repository SHALL fail with an error that names the repository and the folder when the folder holds no clone. They SHALL send no gauge for that repository.

#### Scenario: No sweep made a clone
- **WHEN** `devops roadmap metrics` runs on a data folder with no clone
- **THEN** the log names the repository and the folder, no `devops_cli_project_stars` point arrives, and the command ends with status 1

### Requirement: The cleanup needs a repository list
`cleanup_absent_repositories` SHALL change no key and no clone when its list of configured repositories is empty or holds a name that is no repository.

#### Scenario: An empty list
- **WHEN** `cleanup_absent_repositories` gets an empty list, and a repository has a waiting key of 8 days
- **THEN** each key and the clone of that repository stay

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

### Requirement: A changed issue is new input for the intake row
The due rule of the row `intake` reads the issue changes since the last success of the row. A close, a reopen or a label change by an account other than the Service SHALL be new input for `intake`, in the sweep of an event as in a scheduled sweep. No other row SHALL have a due rule.

#### Scenario: A close and a suspended intake row
- **WHEN** the row `intake` is suspended, an account with no write access closes its own issue, and the sweep of that `issues` `closed` delivery runs
- **THEN** the sweep runs `intake`, `implement`, `stage` and `cleanup`

### Requirement: The cleanup skips a Valkey key that names no repository
The cleanup of absent repositories SHALL take a key under `roadmap:v1:*` for a repository only when its `owner/name` segment is a GitHub repository name. It SHALL skip each other key: no waiting record, no deletion and no error.

#### Scenario: A shared request window key is present
- **WHEN** the cleanup scans `roadmap:v1:*` and finds the shared request window key `roadmap:v1:limits:LIMITER/abc/core/4000/1/hour`, and a repository that the configuration does not name has a waiting record of 8 days
- **THEN** the cleanup completes with no `ValidationError`, deletes the keys and the clone of that repository, and the shared request window key stays

### Requirement: A full sweep gives the cleanup the data folder of the clone
`devops roadmap sweep` SHALL give the cleanup of absent repositories the data folder that the clone folder comes from, so that the cleanup deletes the clone of a removed repository after the 7-day wait.

#### Scenario: A removed repository has a clone folder and a waiting record older than 7 days
- **WHEN** `devops roadmap sweep` runs with no `--repo`, a repository that the configuration does not name has a waiting record older than 7 days, and its clone folder `roadmap/<owner>/<name>/clone` exists in the data folder
- **THEN** the command ends with status 0, the clone folder is gone, and the log holds no error of the cleanup

### Requirement: The near-cap skip reads both hourly windows
`devops roadmap sweep` SHALL skip a low-priority row when less than 15% of the hourly window of `core` is free, or less than 15% of the hourly window of the requests that make content. `RequestWindows.remaining_ratio` SHALL give the smaller one of the two free parts, from 0 to 1.

#### Scenario: A full window of the content requests
- **WHEN** the hourly window of the content requests is full, and the hourly window of `core` has room
- **THEN** `remaining_ratio` gives 0, and the sweep skips the row `redeliver`

### Requirement: A SIGTERM while the sweep holds the lock releases the sweep lock
When a sweep holds the Valkey sweep lock of a repository and gets SIGTERM, `devops roadmap sweep`
SHALL release that lock before the process ends, as it does when the locked block ends for another
reason. The lock SHALL be released one time, and the key
`roadmap:v1:lock:sweep:<owner>/<name>` SHALL be gone when the command ends.

#### Scenario: A SIGTERM during a locked row
- **WHEN** a sweep of `example/repository` holds the sweep lock on the in-memory Valkey server, a due row gets SIGTERM in the main thread, and the SIGTERM handler of the sweep is in place
- **THEN** `devops roadmap sweep` releases the lock one time, the server holds no `roadmap:v1:lock:sweep:example/repository` key, and the command ends with status 143

#### Scenario: A SIGTERM while the lock context holds the lock
- **WHEN** `acquire_sweep_lock` yields `True` on a test Valkey client, and SIGTERM arrives in the main thread inside the block
- **THEN** `lock.release` runs one time and `AttemptKilled` leaves the block with the exit status 143

#### Scenario: The locked block ends for another reason
- **WHEN** the block of `acquire_sweep_lock` ends with no error, and when it ends with an error other than `AttemptKilled`
- **THEN** `lock.release` runs one time in each case

### Requirement: A sweep that SIGTERM stops ends with a nonzero status
`devops roadmap sweep` SHALL end with the exit status of `AttemptKilled` when SIGTERM stops it while it holds the sweep lock, and SHALL NOT name a failed part for that stop. This SHALL hold also when a row changes the exception of the stop into another one or catches it. No later row and no later repository SHALL start, and the stopped row SHALL have no result.

#### Scenario: A row of a sweep gets SIGTERM
- **WHEN** a due row of a sweep of `example/repository` gets SIGTERM while the sweep holds the lock
- **THEN** the command ends with status 143, and no log line names a failed part of the sweep

#### Scenario: A row changes or catches the stop
- **WHEN** a row of a sweep over two repositories gets SIGTERM in a pydantic serializer, or catches the exception of the stop and ends
- **THEN** the command ends with status 143, no later row and no later repository starts, the sweep lock is free, and the row has no job count, no due mark and no entry in the failure ledger

### Requirement: A refused identity writes the halt of the installation
When GitHub refuses the identity in the work of a repository, `devops roadmap sweep` and `devops roadmap metrics` SHALL write the halt of the installation of that repository to `valkey-roadmap`, SHALL write one error line that names the identity, the repository and the command that removes the halt, and SHALL end with status 1.

#### Scenario: GitHub answers with HTTP 401
- **WHEN** a request of a row, or of the metrics of a repository, gets HTTP 401 from GitHub
- **THEN** no other row and no other repository starts, `roadmap:v1:halt:<installation>` holds the identity and the repository, one error line names them, and the command ends with status 1

### Requirement: A run sends no GitHub request during a halt
Before the rows of each repository, `devops roadmap sweep` and `devops roadmap metrics` SHALL read `SharedState.round_hold()` of its installation. With a halt, the run SHALL send no GitHub request for that repository, SHALL write one warning that names the halt, SHALL send no success time, and SHALL end with status 0.

#### Scenario: A halt is in the store
- **WHEN** a test runs `devops roadmap sweep` and `devops roadmap metrics` with a halt of the installation in the store
- **THEN** each command sends 0 GitHub requests, starts no row and ends with status 0

#### Scenario: A person clears the halt
- **WHEN** `devops roadmap halt --clear --confirm` runs, and then the same command runs again
- **THEN** the command does the work of each repository

#### Scenario: Another pod writes the halt during a sweep
- **WHEN** a halt appears while a sweep runs its first repository
- **THEN** the sweep starts no row of the second repository

### Requirement: A sweep during the maintenance pause creates no unit
`devops roadmap sweep --skip-if-paused` SHALL run its rows also during the maintenance pause. The rows SHALL read the pause before each create, and SHALL create no Job and no Workflow during it. `WorkflowTemplate/roadmap-sweep` SHALL pass the option. A sweep without the option SHALL create its units.

#### Scenario: The pause starts between two rows
- **WHEN** a person sets the pause while the first row of a scheduled sweep, or of the sweep of an event, runs
- **THEN** the later rows run, they create 0 Jobs and 0 Workflows, and the command ends with status 0

#### Scenario: A manual sweep during the pause
- **WHEN** a person runs `devops roadmap sweep` with no pause option while the pause is in force
- **THEN** the rows create their units

### Requirement: A sweep in the pause names the event
When the pause is in force at the start of a sweep with `--skip-if-paused`, the sweep SHALL print one line with the end time of the pause and with the event of the sweep. The rows of the event SHALL run again at their interval after the pause.

#### Scenario: A retry comment during the pause
- **WHEN** the maintenance pause is in force, and the sweep of a trusted `implement: retry` comment runs
- **THEN** the rows run, the output names the event `issue_comment.retry`, and the command ends with status 0

### Requirement: A sweep that lost its lock ends its work on the repository
Before each row, the sweep SHALL ask `valkey-roadmap` whether it still owns the lock of the repository. When it does not, the sweep SHALL start no later row of that repository, SHALL write one error line that names the lock, SHALL send no success time for the repository, and SHALL end with status 1 after the other repositories.

#### Scenario: The lock is gone between two rows
- **WHEN** the key of the sweep lock goes away, or another sweep takes it, while a row runs
- **THEN** the next row of that repository does not start, and the next repository gets its work

### Requirement: A row that reads the job clone declares it
A row of `DEFAULT_DUE_TABLE` whose runner calls `_job_clone` SHALL set `needs_clone=True`.

#### Scenario: The guard over each row
- **WHEN** A test reads the source of the runner of each row with `inspect.getsource`, parses it with `ast`, and finds a call to `_job_clone`
- **THEN** The row sets `needs_clone=True`, and the message of a failing assertion names the row

### Requirement: Each runner that reads the clone fails without one and names its row
A runner that reads the job clone SHALL raise `GitOperationError` when its round gives it no clone, and its message SHALL name its row and `needs_clone`.

#### Scenario: The refine adapter without a clone
- **WHEN** A test calls `_run_refine_adapter` with `clone_path=None`
- **THEN** The call raises `GitOperationError` whose message names `refine` and `needs_clone`

### Requirement: The sync of a clone runs fetch, symbolic-ref and checkout without redundant git calls
`ensure_checkout` in `src/devops_cli/roadmap/run.py` SHALL update `refs/remotes/origin/HEAD` via `git -c remote.origin.followRemoteHEAD=always fetch --prune origin`, read it with `symbolic-ref`, check out the tip with `checkout --force -B` without `reset --hard`, and write `user.name`/`user.email` only at clone time and on the first sync per clone in a process. The Service image SHALL install git >= 2.48 from Debian `trixie-backports`, verified by `service-smoke`.

#### Scenario: Second sync runs three git commands and follows default-branch renames
- **WHEN** `uv run pytest tests/roadmap/test_roadmap_run_checkout.py` runs
- **THEN** a second sync runs only `fetch`, `symbolic-ref`, and `checkout`, default-branch renames and tracked-file discards succeed, and dangling remote HEAD raises `GitOperationError` naming `git symbolic-ref`
