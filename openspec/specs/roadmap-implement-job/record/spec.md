# roadmap-implement-job/record Specification

## Purpose
The record of an implement run: the job record, the trace, the comment of each run, the spend and the token counts, and the metrics of the outcomes and the failures.

## Requirements

### Requirement: Prepare clears the marks of the run before
`prepare` SHALL clear the marks of the run before: `implement.result`, `implement.published_sha` and `implement.repair_rounds`. It SHALL write `implement.pr` with the pull request of the target, or clear it for a new branch.

#### Scenario: The repair rounds of the Job before
- **WHEN** the record holds 3 repair rounds of the Job before, and a new Job starts
- **THEN** `prepare` clears `implement.repair_rounds`

#### Scenario: A draft that a person closed
- **WHEN** the first Job opened draft 5 and stopped, a person deleted the branch, and the next Job runs
- **THEN** the next Job opens a new draft for its branch and writes nothing to draft 5

### Requirement: A dry run makes no request
`--dry-run` SHALL make no request, SHALL return the plan type marked as a dry run, and SHALL list the reads and the writes of a run in order.

#### Scenario: Dry run
- **WHEN** `devops roadmap implement --dry-run` runs
- **THEN** no git command runs, no GitHub request is made, and the output lists the requests of a run

### Requirement: The report reads the item again
`_report` SHALL read the live item (`fresh=True`) after it reads the Job log and before it decides whether the Job left a stop, and SHALL check `_settles_as_stop` on the refreshed item before `write_status` writes a stop. Any runner result or stop written in that window SHALL keep its Status and failure class.

#### Scenario: The runner stops while the report reads the log
- **WHEN** the item is In Progress in the listing of the round, and the runner writes its stop with the class `timeout` while the report reads the log of the Job
- **THEN** the record keeps the class `timeout`, the report names `timeout`, and the counter for `timeout` grows by 1

#### Scenario: A runner Job that drafted without Valkey keeps In Review even with stale brain cache
- **WHEN** `valkey-devops` holds a fresh `brain-issue` cache entry with `Status: In Progress` and no `implement.result`, while GitHub holds `Status: In Review` and `implement.result="drafted"` written by a runner Job without Valkey credentials, and `_report` runs
- **THEN** `_report` reads the live issue from GitHub, posts no stop comment, leaves `Status: In Review` and `implement.stopped` unset, records `implement.job_state="succeeded"`, and releases `owner/service`

### Requirement: The metric labels are classes of the taxonomy
Each panel and alert rule of `k8s/` that reads `devops_cli_service_implement_failures_total` SHALL match the label `class` only with values of the taxonomy.

#### Scenario: A matcher with an unknown value
- **WHEN** `uv run devops grafana dashboards lint k8s/devops/dashboards` and `promtool check rules k8s/devops/monitoring/prometheus-rules-values.yaml` run
- **THEN** every `class` matcher on `devops_cli_service_implement_failures_total` uses only values of the failure taxonomy

### Requirement: Implement job outcome counter
The roadmap Service SHALL increment `devops_cli_service_implement_jobs_total` with the labels `repo`, `item_class` and `result` once for each reported Job, except a left-out Job that counts no attempt. The `result` SHALL be the state of the Job (`succeeded`, `failed` or `gone`) when the report finds no failure class. When it finds one, the `result` SHALL be `evicted` for a pod that the kubelet evicted, `stopped` for a Job that ended Complete with a stop of its runner, and `failed` otherwise.

#### Scenario: A reported runner Job counts once
- **WHEN** A round reports a runner Job for repository `owner/repo` and item class `feat` that ended Complete with the result `drafted`.
- **THEN** The series `devops_cli_service_implement_jobs_total{repo="owner/repo",item_class="feat",result="succeeded"}` increases by one.

#### Scenario: A stop that the runner wrote before it exited 0
- **WHEN** A round of `example/app` reports a runner Job that ended Complete, and its item holds the stop with the class `parser`.
- **THEN** The series with `result` `stopped` increases by one, the series with `result` `failed` or `succeeded` does not change, the failures counter for `parser` and `example/app` increases by one, and a second round adds nothing.

#### Scenario: An evicted pod
- **WHEN** A round of `example/app` reports a runner Job whose pod the kubelet evicted.
- **THEN** The series with `result` `evicted` increases by one, the series with `result` `failed` does not change, and the failures counter counts the class once.

#### Scenario: An unschedulable pod
- **WHEN** The Service ended a Workflow whose pod stayed unschedulable for more than 10 minutes, and a round reports it.
- **THEN** The item records the failure class `unschedulable`, not `timeout`.

#### Scenario: A left-out Job that counts no attempt
- **WHEN** A round reports a first Job with the result `skipped` for an item.
- **THEN** No series of the counter changes.

#### Scenario: A Job that failed at its start
- **WHEN** A round of `example/app` reports a Job of the class `job_start_failed`, which counts no attempt of its item.
- **THEN** The series with `result` `failed` increases by one.

### Requirement: Repair rounds counter
The roadmap Service SHALL increment `devops_cli_service_implement_repair_rounds_total` with the labels `repo` and `item_class` by the repair-round count of each reported Job.

#### Scenario: Repair rounds add to the counter
- **WHEN** a reported Job records two repair rounds for repository `owner/repo` and item class `feat`
- **THEN** the series `devops_cli_service_implement_repair_rounds_total{repo="owner/repo",item_class="feat"}` increases by two

### Requirement: Token counter
The roadmap Service SHALL increment `devops_cli_service_implement_tokens_total` with the labels `repo` and `item_class` by the tokens that the reported runner Job spent, and not by the tokens of earlier Jobs of the item.

#### Scenario: Tokens add to the counter
- **WHEN** A reported runner Job for repository `owner/repo` and item class `feat` records 1,000 tokens.
- **THEN** The series `devops_cli_service_implement_tokens_total{repo="owner/repo",item_class="feat"}` increases by 1,000.

### Requirement: Counted spend
The job record holds the spend of all Jobs of the item, so the roadmap Service SHALL keep the counted token total in the job record key `implement.spend_counted`. It SHALL add only the difference between the spend and that total to the token counter, and SHALL write the new total in the same write that records the state of the Job.

#### Scenario: A second Job counts only its own tokens
- **WHEN** The record of an item holds 1,500 tokens when its first Job is reported, and 4,000 tokens (the sum of both Jobs) when its second Job is reported.
- **THEN** The series increases by 1,500 at the first report and by 2,500 at the second, and `implement.spend_counted` holds `1500` and then `4000`.

### Requirement: Counted spend edge cases
A spend below the counted total SHALL count whole once and become the counted total. A record with no `implement.spend_counted` SHALL count its whole spend once.

#### Scenario: A spend below the counted total counts whole
- **WHEN** The record holds 900 tokens in `implement.spend` and `1500` in `implement.spend_counted` when a Job is reported.
- **THEN** The series increases by 900 and `implement.spend_counted` holds `900`.

#### Scenario: A record of an older version counts its spend once
- **WHEN** The record holds 1,500 tokens in `implement.spend` and no `implement.spend_counted` when a Job is reported.
- **THEN** The series increases by 1,500 and `implement.spend_counted` holds `1500`.

#### Scenario: A Job that spent nothing adds nothing
- **WHEN** The record holds 1,500 tokens in both `implement.spend` and `implement.spend_counted` when a Job is reported.
- **THEN** The series does not increase.

### Requirement: Consecutive-failure gauge
The roadmap Service SHALL expose `devops_cli_service_implement_consecutive_failures` with the labels `repo` and `class`, and the gauge SHALL hold the number of failures in a row of that class. A failure SHALL be a stop, or a Job that failed with no result on an item that the round does not stop.

#### Scenario: A stop increments its class gauge
- **WHEN** A reported stop has class `tests` and the gauge for `tests` is 1.
- **THEN** The gauge `devops_cli_service_implement_consecutive_failures{repo="owner/repo",class="tests"}` becomes 2.

#### Scenario: A failed Job with no result of a closed item increments its class gauge
- **WHEN** A reported Job failed with no result, its item is closed, the class of its end is `oom`, and the gauge for `oom` is 0.
- **THEN** The gauge `devops_cli_service_implement_consecutive_failures{repo="owner/repo",class="oom"}` becomes 1.

### Requirement: Consecutive-failure gauge persists
The roadmap Service SHALL keep the consecutive-failure gauge value in a state record and SHALL report the same value after a restart.

#### Scenario: A restart keeps the gauge value
- **WHEN** A Service stops with `devops_cli_service_implement_consecutive_failures{repo="owner/repo",class="tests"}` at 2 and a new Service starts from the same state record.
- **THEN** The new Service exposes the same gauge value 2.

### Requirement: Different class resets the earlier gauge
The roadmap Service SHALL set the consecutive-failure gauge of a class to zero when a stop of another class follows.

#### Scenario: A different class resets the earlier gauge
- **WHEN** The gauge for class `tests` is 2 and the next reported stop has class `timeout`.
- **THEN** The gauge for `tests` becomes 0 and the gauge for `timeout` becomes 1.

### Requirement: Delivered item resets the earlier gauge
The roadmap Service SHALL set the consecutive-failure gauge of a class to zero when a delivered item follows.

#### Scenario: A delivered item resets the earlier gauge
- **WHEN** The gauge for class `tests` is 2 and a runner Job reports a delivered item.
- **THEN** The gauge for `tests` becomes 0.

### Requirement: The comment of a run carries the marker of the run
The comment of the job on the pull request SHALL start with the marker of the implement job, and its second line SHALL be `<!-- devops roadmap implement run: <job> -->`, where `<job>` is the value of `implement.job`, or `manual` when the record holds none.

#### Scenario: The marker of a runner Job
- **WHEN** the record holds `implement.job` and the job posts its comment
- **THEN** the first line is the marker of the implement job and the second line names the run

#### Scenario: A job with no job record
- **WHEN** the record holds no `implement.job`
- **THEN** the second line of the comment names the run `manual`

### Requirement: A reported Job writes no second line
The implement report MUST write no result line for an item whose live record already holds `implement.job_state`.

#### Scenario: Two reports of one ended Job
- **WHEN** a test calls `_report` twice for the same ended runner Job and the same GitHub record
- **THEN** the test observes one `roadmap job result:` line for the Job, and the second call writes no line

### Requirement: The record write precedes the result line
The implement report SHALL write `implement.job_state` to the GitHub record before it emits the `roadmap job result:` line.

#### Scenario: Order of the record write and the result line
- **WHEN** a test runs `_report` for an ended Job with a store recording the moment `implement.job_state` is written
- **THEN** no `roadmap job result:` line has been logged when `implement.job_state` is written, and one line is present when `_report` returns

### Requirement: A stopped Job with no spend writes zero
The implement result line of a stopped Job with no `implement.spend` MUST hold `tokens=0` and the recorded failure class.

#### Scenario: A stopped Job with no spend
- **WHEN** a test reports an ended Job with `result=stopped`, a failure class and no `implement.spend`
- **THEN** the result line holds `result=stopped`, the failure class and `tokens=0`

### Requirement: The job record of a run
The job SHALL keep `implement.sha` (the commit it ended on), `implement.branch`, `implement.pr`, `implement.plan_summary`, `implement.checked_sha`, `implement.published_sha`, `implement.stopped`, `implement.result`, `implement.spend`, `implement.tools`, `implement.brain` and `implement.repair_rounds` in the job record of the item. The spend SHALL be the sum of the model requests and tokens of every Job of the item that reached `publish`. `publish` SHALL write the record when the run ends.

#### Scenario: Spend
- **WHEN** an earlier Job spent 3 requests and the run of this Job spends 4
- **THEN** the record of the spend holds 7 requests

#### Scenario: The branch
- **WHEN** the job takes a Staged item and a Planned item to a draft pull request
- **THEN** the record of each holds its branch and its pull request

#### Scenario: A record of an older version
- **WHEN** the spend of a record holds keys that this version does not read
- **THEN** the record loads and the spend adds

#### Scenario: The project brain
- **WHEN** a run of a public repository got a digest with two entries
- **THEN** `implement.brain` holds the arm, the ids of the two public entries and the counts, and no text of an entry

### Requirement: A run has one comment on the pull request
The job SHALL read the comments of the pull request once and post one comment for its run, with the warnings about the repository, the count of tool calls and errors and the repair rounds. A stopped run SHALL add the line that links the stop comment. It SHALL write no comment when it has nothing to show.

#### Scenario: A repository with no Makefile
- **WHEN** a run ends at the draft in a repository with no `Makefile`
- **THEN** the pull request holds one comment with the marker of the run that names the `Makefile`

### Requirement: A retry clears the counted spend
The job SHALL clear `implement.spend_counted` with `implement.spend` at the start of a retry.

#### Scenario: A retry starts the count from zero
- **WHEN** a person retries an item whose record holds `implement.spend_counted`, and the new Job starts
- **THEN** the record holds no `implement.spend_counted`

### Requirement: Publish records updated stage.text_hash for marked runs
When a run with `plan_older=True` publishes a commit, `_publish_done` SHALL write the run's `text_hash` to `stage.text_hash`, preventing `review_facts.read_facts` from flagging the same text as changed again.

#### Scenario: Marked run publish refreshes stage.text_hash
- **WHEN** `_publish_done` publishes a marked run with `text_hash` and `review_facts.read_facts` later evaluates the item
- **THEN** `stage.text_hash` holds `text_hash`, giving `text_changed=False` for that body and `text_changed=True` after another edit

### Requirement: A re-read of an issue that is no item names the reason

When the implement run re-reads an issue that is no item, it SHALL raise `RoadmapImplementError` with the first reason that the issue is no item: the issue does not exist or is a pull request; its author is in `roadmap.skip_authors`; it is the onboarding issue; it has no Priority label.

#### Scenario: The run re-reads an onboarding issue

- **WHEN** a test in `tests/roadmap/implement/test_roadmap_implement_phases.py` re-reads an onboarding issue
- **THEN** the raised error gives the onboarding reason, and `uv run pytest tests/roadmap/implement/test_roadmap_implement_phases.py -q` passes

### Requirement: The record of the failures in a row holds the times and the runner digest
The field `consecutive` of `roadmap:v1:failures:<owner>/<name>` SHALL hold the class, the count, the time of the last failure, the time when a hold of the implement lane began and the digest of the runner image of the Job that failed. The record SHALL stay one key and one write. A value that holds only the class and the count SHALL read as a record with no time and no digest.

#### Scenario: A round trip
- **WHEN** a record with the class `job_start_failed`, count 3, both times and a digest is written and read
- **THEN** the read gives the same five values

#### Scenario: A record of an earlier release
- **WHEN** the value of the field is `{"class": "types", "count": 2}`
- **THEN** the read gives the class `types` and count 2 with no time and no digest, and the lane is not held

### Requirement: Three Jobs in a row that fail at their start begin a hold
The third Job in a row of the class `job_start_failed` in one repository SHALL begin the hold of its implement lane, at the time of that failure. A later failure with 0 tokens SHALL keep the start time of the hold, whatever its class, and SHALL move the time of the last failure and the digest to its Job. A failure with more than 0 tokens and a delivery SHALL each end the hold.

#### Scenario: The third failure
- **WHEN** a round reports the third Job in a row of the class `job_start_failed`
- **THEN** the lane is held since the time of that failure, and after the second Job it is not held

#### Scenario: A failure of another class with no token
- **WHEN** the lane is held and a Job fails with the class `oom` and 0 tokens
- **THEN** the hold keeps its start time, and the record holds the time and the digest of that Job

#### Scenario: Two failures and then another class
- **WHEN** 2 Jobs fail with the class `job_start_failed` and the next Job fails with the class `types`
- **THEN** the record holds `types` with count 1, and the lane is not held

#### Scenario: A failure with tokens
- **WHEN** the lane is held and a Job fails with 40 tokens
- **THEN** the lane is not held

#### Scenario: A delivery
- **WHEN** the lane is held and a Job delivers its item
- **THEN** the record is gone and the lane is not held

### Requirement: A gauge holds the start time of the hold
Each implement round of a held lane SHALL send the gauge `devops_cli_service_implement_hold_start_timestamp_seconds` with the start time of the hold in Unix seconds and the labels `repo` and `class`, where `class` is `job_start_failed`. A round of a lane that is not held SHALL send no series of the gauge, because a sweep pod has a limit of 150 OTLP series.

#### Scenario: A held lane
- **WHEN** a round runs for a repository whose lane is held since 2026-12-14T02:00:00Z
- **THEN** the OTLP export holds the gauge at 1797213600 with that `repo` and the `class` `job_start_failed`

#### Scenario: A lane that is not held
- **WHEN** a round runs for a repository with no hold, and the lane of another repository is held
- **THEN** the OTLP export holds no series of the gauge

### Requirement: The implement run records the spend of an agent crash after a model call
When an unexpected error ends the agent phase after at least one model request completed, the
phase `publish` SHALL write `implement.spend` with the tokens of the model calls of that run and
with the spend that the record held before the run. It SHALL write `implement.result` as `stopped`,
`implement.failure` as the class of the report and `implement.stop_error` as the class name of the
error.

#### Scenario: Crash after one model call
- **WHEN** a test runs the agent phase of an item with a model that answers one tool call and raises
  `RuntimeError` on its next request, and then runs the publish phase
- **THEN** the record of the item holds `implement.spend` with the input and output tokens of the
  answered call, `implement.result` equal to `stopped`, `implement.failure` equal to `ci_infra` and
  `implement.stop_error` equal to `RuntimeError`

### Requirement: An error before the first model call keeps the start failure
When an error that the agent phase does not handle, such as a `RuntimeError`, ends that phase
before any model request completed, the record SHALL hold no `implement.spend` and no
`implement.result`, and the round SHALL give the failed Job the class `job_start_failed` with
0 tokens and SHALL count the Job in the lane hold.

#### Scenario: Failure before the first model call
- **WHEN** a test runs the agent phase of an item with a model that raises `RuntimeError` on its
  first request, and reports the failed Job whose record holds no `implement.result` and no
  `implement.spend` and whose log holds an error line of the CLI
- **THEN** the implement result line holds the class `job_start_failed` and `tokens=0`, and the
  record holds no `implement.failure`
- **AND** 3 such Jobs of one repository in a row hold the implement lane of that repository

### Requirement: A Job with recorded spend and no result is no start failure and holds no lane
The round SHALL NOT give the class `job_start_failed` to a Job whose record holds tokens that no
earlier round counted, even when the Job recorded no `implement.result` and its log holds an error
line of the CLI. The class of such a Job SHALL be the class of its log, its pod end and its tokens
(`ci_infra` when no other rule matches). 3 such Jobs of one repository in a row SHALL NOT hold the implement lane.

#### Scenario: Crash with recorded spend
- **WHEN** a test reports an ended implement Job of an In Progress item whose record holds
  `implement.spend` with tokens, no `implement.result` and no `implement.stopped`, and whose log
  holds the line `agent call 1` of a tool call and then an error line of the CLI
- **THEN** the class of the Job is `ci_infra` and the item holds `implement.failure` equal to
  `ci_infra`

#### Scenario: Three spent crashes in a row
- **WHEN** a round reports 3 implement Jobs of one repository in a row, each with recorded spend and
  no result, and the runner image did not change
- **THEN** the record of the failures in a row holds no hold start time, and the round starts the
  Job of the next due item
