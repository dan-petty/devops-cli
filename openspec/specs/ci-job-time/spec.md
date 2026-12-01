# ci-job-time Specification

## Purpose
How `devops ci job-time` finds out whether a CI job, by default the test job, still averages less than five minutes, with one minute of tolerance, over its last runs on `main`, or over its last pull request runs for a job that no push starts, so that AGENTS.md rule 5 is checked on the history of the runner and not on the one run of a pull request.

## Requirements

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

### Requirement: The time of a run covers the shard jobs of the check
The time of a run SHALL be the run time of the job of that name plus the longest run time of its shard jobs, whose names start with that name, a space and an opening parenthesis. The run time of a job SHALL be the time from its start on a runner to its end. The rest of the span from the first start to the end of the job SHALL be the queue time of the run. The command SHALL print the queue time on its own line and SHALL NOT count it against the limit.

#### Scenario: A run with shard jobs
- **WHEN** a run holds the shard jobs `Tests & Coverage (shard 1 of 3)` to `(shard 3 of 3)` that started at 0 s, 3 s and 5 s and ended at 180 s, and the job `Tests & Coverage` that started at 190 s and ended at 250 s
- **THEN** the time of the run is 240 seconds and its queue time is 10 seconds

#### Scenario: A run that waited for runners
- **WHEN** the slowest shard job of a run ran for 427 seconds, the job `Tests & Coverage` ran for 45 seconds, and the span from the first start of a shard to the end of the job is 975 seconds
- **THEN** the time of the run is 472 seconds and its queue time is 503 seconds

#### Scenario: The limit does not count the queue time
- **WHEN** the one run read ran for 472 seconds and waited 503 seconds, and the user runs the command with `--runs 1 --limit 480`
- **THEN** the command exits 0 and prints the queue time of 503 seconds on its own line, and with `--limit 460` it exits 1

#### Scenario: A run with a job of a longer name
- **WHEN** a run holds a job named `Tests & Coverage Report` that started before the job `Tests & Coverage`
- **THEN** the job `Tests & Coverage Report` does not change the time of the run

### Requirement: A short read never passes
The command SHALL exit 1 when GitHub gave fewer runs of the job than the command asked for, and its output SHALL name how many it read and how many it asked for. The mean of fewer runs SHALL NOT pass.

#### Scenario: Three runs of twenty
- **WHEN** only 3 runs hold the job, each inside the limit, and the user runs `devops ci job-time`
- **THEN** the command exits 1 and the output says that only 3 of the last 20 runs were read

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

### Requirement: A dry run makes no request
With `--dry-run` the command SHALL make no request to GitHub. It SHALL list the listing of runs and the request for the jobs of each run, as `devops` dry runs list their requests.

#### Scenario: Dry run
- **WHEN** the user runs `devops ci job-time --dry-run`
- **THEN** the command exits 0, GitHub receives no request, and the output names the listing of the runs of `ci.yml`

### Requirement: The workflow runs the check on main
The workflow `ci.yml` SHALL hold a job that runs `devops ci job-time --file-issue` on its daily schedule and on a manual run, and on no other event. No job SHALL wait for it. The job SHALL read the history of `main` with a token that can only read the repository contents and the Actions runs and write issues. The concurrency group of `ci.yml` SHALL hold the event name, so that a push to `main` does not cancel the schedule run.

#### Scenario: The daily schedule
- **WHEN** the schedule starts `ci.yml`
- **THEN** the run has a job `Test Job Duration` that runs `devops ci job-time --file-issue`

#### Scenario: A push to main
- **WHEN** a commit is pushed to `main`
- **THEN** the run has no job `Test Job Duration`, so the run is green when its other jobs pass

#### Scenario: A pull request
- **WHEN** a pull request is opened or updated
- **THEN** the run has no job `Test Job Duration`

#### Scenario: A push during the schedule run
- **WHEN** a commit is pushed to `main` while the schedule run of `ci.yml` runs
- **THEN** the push run is in another concurrency group, and the schedule run is not cancelled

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

### Requirement: The alarm issue holds the report one time
The report SHALL be between the lines `<!-- devops ci job-time report: start -->` and `<!-- devops ci job-time report: end -->` in the body of the alarm issue. A run SHALL read the body of the open issue from GitHub, replace only the report in it, or add the report at its end when it holds none, and keep the alarm line and all other text. It SHALL post no comment, and SHALL send no change when the body already holds the same report.

#### Scenario: A later run replaces the report
- **WHEN** the run of one day filed the issue with a mean of 400 seconds, a person then added text above and below the report, and the run of the next day reads a mean of 500 seconds
- **THEN** the body holds one report, with the mean of 500 seconds, and the text of the person and the alarm line stay

#### Scenario: The same report
- **WHEN** the body of the open issue already holds the report that the run makes
- **THEN** the command sends no change and posts no comment

### Requirement: No issue request without a breach
With `--file-issue`, a mean inside the limit or a short read SHALL make no search and no write. A dry run SHALL list the search, the read and the change of the body of the open issue, and the new issue, each with its condition, and make no request. It SHALL list no comment.

#### Scenario: No breach
- **WHEN** the mean is inside the limit, or only 3 of 20 runs could be read
- **THEN** the command searches no issue and writes nothing

#### Scenario: Dry run with the issue
- **WHEN** the user runs `devops ci job-time --file-issue --dry-run`
- **THEN** the plan lists the issue search, the `GET` and the `PATCH` of the issue, and the new issue, lists no comment, and GitHub receives no request

### Requirement: The test jobs skip the bytecode compile
`setup-toolchain` SHALL take a `compile-bytecode` input with the default `true`, and the `test-shard`, `changed-tests`, `job-time` and Service Image Tests jobs SHALL pass `false`.

#### Scenario: A test job synchronizes dependencies
- **WHEN** the `test-shard` job runs `setup-toolchain` with `compile-bytecode: "false"`
- **THEN** `uv sync` runs without `--compile-bytecode`

#### Scenario: A job that keeps the compile
- **WHEN** a job calls `setup-toolchain` with no `compile-bytecode`
- **THEN** `uv sync` runs with `--compile-bytecode`

### Requirement: The release image jobs of the release workflow are checked
The `devops ci job-time` command SHALL read the jobs `Build`, `Verify` and `Attest & Tag` of `MCP Server Image` and of `Runner Image`, which the Actions API names `Publish / <image> / <job>`, such as `Publish / Runner Image / Build`, in `release.yml` on `main` over their last 10 completed runs. Each job SHALL be one check with a limit of 360 seconds. The command SHALL print the mean of each job and SHALL exit 1 when a mean is over its limit or a read is short.

#### Scenario: Both release image jobs are measured
- **WHEN** the last 10 release runs give the three jobs of both images their own times, the runs between them hold only the release job and one skipped job `Publish`, and the test job is inside its limit
- **THEN** the output names the mean of each of the six jobs, and the command exits 0

#### Scenario: A release image job over the limit files one P0 issue
- **WHEN** the last 10 release runs give `Publish / Runner Image / Verify` 380 seconds each, every other check is inside its limit, and the user runs `devops ci job-time --file-issue`
- **THEN** the command files one issue titled `fix(ci): Publish / Runner Image / Verify averages 380 s, over the 360 s limit` with the labels `type/bug`, `scope/ci`, `status/new` and `priority/p0-critical`, and exits 1

#### Scenario: A mean at the limit files no issue
- **WHEN** each of the last 10 runs of `Publish / Runner Image / Build` took 360 seconds, every other check is inside its limit, and the user runs `devops ci job-time --file-issue`
- **THEN** the command exits 0 and makes no issue request

#### Scenario: A short read of the release runs never passes
- **WHEN** only 2 completed runs of the release workflow hold the release image jobs, and the user runs `devops ci job-time --file-issue`
- **THEN** the command exits 1, its output says that only 2 of the last 10 runs of `Publish / MCP Server Image / Build` were read, and it makes no issue request

#### Scenario: An option reads one check
- **WHEN** the user runs `devops ci job-time --workflow release.yml --job "Publish / Runner Image / Build" --runs 5` and the last 5 release runs gave that job 200 seconds each
- **THEN** the command prints one mean of 200 seconds, reads no other job, and exits 0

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
