## ADDED Requirements

### Requirement: The DevContainer Image job of its pull request runs is checked
The `devops ci job-time` command SHALL read the job `DevContainer Image` of `devcontainer-image.yml` over its last 10 completed `pull_request` runs, with a limit of 360 seconds. The read SHALL ask for `event=pull_request` and SHALL send no `branch` parameter.

#### Scenario: The 10 runs of the issue
- **WHEN** the last 10 completed pull request runs of `DevContainer Image` took 456, 441, 423, 334, 487, 405, 424, 423, 437 and 338 seconds, and the user runs `devops ci job-time`
- **THEN** the output names the job `DevContainer Image`, 10 runs and a mean of 417 seconds, and the command exits 1

#### Scenario: The request asks for pull request runs and no branch
- **WHEN** the command reads the runs of `devcontainer-image.yml`
- **THEN** the requested listing URL holds `event=pull_request` and holds no `branch` parameter

### Requirement: The DevContainer Image alarm files one P0 issue over the limit
With `--file-issue`, the `devops ci job-time` command SHALL send one issue request with the label `priority/p0-critical` when the mean of the `DevContainer Image` runs is over 360 seconds, and no issue request when it is at most 360 seconds.

#### Scenario: A mean over the limit files one P0 issue
- **WHEN** the mean of the 10 runs is 416.8 seconds and the user runs `devops ci job-time --file-issue`
- **THEN** the command sends one issue request that names `DevContainer Image` and holds the label `priority/p0-critical`, and exits 1

#### Scenario: A mean at the limit files no issue
- **WHEN** each of the last 10 runs of `DevContainer Image` took 360 seconds and the user runs `devops ci job-time --file-issue`
- **THEN** the command sends no issue request and exits 0

## MODIFIED Requirements

### Requirement: The mean time of the test job over its last runs is checked
The `devops ci job-time` command SHALL read from the GitHub Actions API the time of a named check in the last completed runs of a workflow on a branch. A check reads `push` runs unless it names another event. By default it SHALL read `Tests & Coverage` of `ci.yml` on `main`, 20 runs, with a limit of 360 seconds. The command SHALL exit 0 when the mean is not over the limit, and exit 1 when it is, and SHALL print each run time and the mean.

#### Scenario: The mean is inside the limit
- **WHEN** the last 20 runs of the job took 100 seconds each and the user runs `devops ci job-time`
- **THEN** the command exits 0 and the output names the mean of 100 seconds and the limit of 360 seconds

#### Scenario: The mean is over the target and inside the tolerance
- **WHEN** the last 20 runs of the job took 330 seconds each and the user runs `devops ci job-time`
- **THEN** the command exits 0

#### Scenario: The mean is over the limit
- **WHEN** the last 20 runs of the job took 400 seconds each and the user runs `devops ci job-time`
- **THEN** the command exits 1 and the output names the mean of 400 seconds and says that it is over the limit

#### Scenario: The mean is on the limit
- **WHEN** the mean of the runs is exactly the limit
- **THEN** the command exits 0

#### Scenario: One slow run among fast ones
- **WHEN** 19 of the 20 runs took 250 seconds and one took 400 seconds
- **THEN** the mean is 257.5 seconds and the command exits 0

#### Scenario: The count and the limit are options
- **WHEN** the user runs the command with `--runs 2 --limit 120` and the last two runs took 100 and 200 seconds
- **THEN** the command exits 1, and with `--limit 150` it exits 0

### Requirement: The conclusion of the job counts, not the conclusion of the run
The command SHALL list the completed runs of the workflow of the event of the check, on the branch of the check when it has one, whatever their conclusion. A run SHALL count when its job of the given name ended with `success`, `failure` or `timed_out`, and has a start and an end. Any other run SHALL NOT count and SHALL NOT take a place among the wanted runs. A run that failed for another job still holds the time of the test job, and a slow run that failed is the run the check must see.

#### Scenario: A run without the job
- **WHEN** the newest run has no job of that name and the older runs have it
- **THEN** the run is left out and the runs after it are read in its place

#### Scenario: A job that was cancelled
- **WHEN** the job was cancelled in one run
- **THEN** that run is left out

#### Scenario: A job that failed or timed out
- **WHEN** the job failed or timed out in one run, and the run concluded with a failure
- **THEN** the time of the job counts as one of the wanted runs

#### Scenario: A slow failed run among fast ones
- **WHEN** 19 of the 20 runs took 250 seconds and one failed run took 600 seconds
- **THEN** the mean is 267.5 seconds and the command exits 1 for a limit of 260 seconds
