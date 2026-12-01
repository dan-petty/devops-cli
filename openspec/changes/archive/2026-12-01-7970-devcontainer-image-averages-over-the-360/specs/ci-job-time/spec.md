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

### Requirement: A check with no branch is named by its event
The scope of a check SHALL be its branch, or its event when it has no branch. The command SHALL name this scope in the title of its table, in the report and in the alarm line of the check.

#### Scenario: The alarm of the pull request runs
- **WHEN** the mean of the `DevContainer Image` runs is over the limit and the user runs `devops ci job-time --file-issue` with no open issue
- **THEN** the body of the filed issue says that the runs are on `pull_request` and ends with the line `<!-- devops-ci-job-time: DevContainer Image of devcontainer-image.yml on pull_request -->`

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

### Requirement: Only the wanted runs are read
The command SHALL follow the next link of the listing of runs. The checks of one workflow, event, branch and count SHALL share one read, which asks for the jobs of each run one time. A read SHALL stop once each of its checks has its wanted runs, or once it read the jobs of 100 runs. The output of a short read SHALL name the bound of 100 runs. A `--runs` above 100 of `devops ci job-time` or `devops ci durations` SHALL be a usage error that names the bound.

#### Scenario: A second page of runs
- **WHEN** the listing links a next page
- **THEN** the runs of the next page count when the first page holds fewer than the wanted runs

#### Scenario: No more requests than needed
- **WHEN** the listing holds 12 runs and 10 are wanted
- **THEN** the command asks for the jobs of the first 10 runs only

#### Scenario: One read for the checks of one workflow
- **WHEN** the command reads the six release image checks of `release.yml` on `main`
- **THEN** it lists the runs one time and asks for the jobs of each run one time

#### Scenario: No run holds the job
- **WHEN** the listing of `release.yml` holds 150 runs on two pages, and no run holds a release image job
- **THEN** the command asks for the jobs of the first 100 runs only, reads no second page, exits 1, and its output names the bound of 100 runs

#### Scenario: A count above the bound
- **WHEN** the user runs `devops ci job-time --runs 101` or `devops ci durations --runs 101`
- **THEN** the command exits 2 with a usage error that names the bound of 100 runs, and sends no request

### Requirement: A mean over the limit has one P0 issue
With `--file-issue` and a full read over the limit, the command SHALL write its report into the lowest open issue whose body holds the line `<!-- devops-ci-job-time: <job> of <workflow> on <scope> -->` of the check, which an issue search for `devops-ci-job-time` finds. With none open, it SHALL file one that holds the report and ends with that line, with the labels `type/bug`, `scope/ci`, `status/new` and `priority/p0-critical`. It SHALL print the address of the issue and still exit 1.

#### Scenario: No open issue holds the alarm
- **WHEN** the mean of 20 runs is 400 seconds, and the only issue with the line of the check is closed, and the user runs `devops ci job-time --file-issue`
- **THEN** the command files one issue titled `fix(ci): Tests & Coverage averages 400 s, over the 360 s limit` with the four labels and a body that ends with the line, and exits 1

#### Scenario: An open issue holds the alarm
- **WHEN** the mean is over the limit and an open issue holds the line of the check under a title that a person changed
- **THEN** the command writes the report into the body of that issue, posts no comment and files no issue

#### Scenario: An issue holds the alarm of another check
- **WHEN** the only open issues hold the line of another check or the word `devops-ci-job-time` in other text
- **THEN** they do not count as the alarm issue of the check
