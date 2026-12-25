# Design

## Context

An implement Job that fails at its start leaves its item Blocked, with the class of a check tool that its log names (#11389). The next round starts another Job for the next item of the same repository. The class comes from `classify_failure` (`src/devops_cli/roadmap/failure.py`), which reads the text with `_CAUSE_RULES` and then with `_CHECK_RULES`. The log of 2026-12-14 held a warning that quotes a source line of pydantic-ai with `# pyright: ignore[...]`, so the rule `\bpyright\b` gave `types` and the action `repair`.

The Service already keeps the number of failures in a row of one class in the Valkey field `consecutive` of `roadmap:v1:failures:<owner>/<name>` (`src/devops_cli/roadmap/state_stores.py`). It turns the number into the gauge `devops_cli_service_implement_consecutive_failures` and the alert `RoadmapServiceImplementConsecutiveFailures` (`docs/CLUSTER.md`). No code reads the number to hold a Job.

`run_implement_round` (`src/devops_cli/roadmap/implement/implement_submit.py`) reports the Jobs that ended, and then reads `roadmap.implement.max_parallel_jobs` in two places: before the plan of the round, and again for the free slots after it. In each place, no free slot gives `waiting=True` and no write for an item that is due.

## Goals / Non-Goals

Goals:

- One class, `job_start_failed`, for a Job that fails at its start, with the action `retry`, whatever names the log holds.
- A hold of the implement lane of one repository after 3 such Jobs in a row. The row logs it, and `devops roadmap explain` shows its cause and its start time.
- One test Job at a time when the runner image changes, or 1 hour after the last failure. A model call of a Job ends the hold.
- Such a Job counts no attempt of its item and does not block the item.

Non-goals:

- No guard that reads the required checks of `main`. The issue says that the red `main` of #10639 (closed as completed) was not the cause. The three required checks were green on all 14 commits of `main` in that night.
- No change to the stage, review or fix-checks lanes.
- No new store, no new dependency, no new setting and no new exception class.

## Decisions

### Decision 1: the class `job_start_failed`, before the check rules

`src/devops_cli/roadmap/failure.py`:

- `FailureClass.JOB_START_FAILED = "job_start_failed"`, and `ACTION_BY_CLASS[FailureClass.JOB_START_FAILED] = FailureAction.RETRY`.
- No entry in `RETRY_AFTER`. That table holds the wait of the stage and refine lanes, and these lanes never get the class. The guard `test_retry_after_has_a_key_for_each_class_of_class_by_exception_and_the_stored_class` fails for an entry that no lane stores.
- `FailureEvidence` gains `result: str | None = None` and `tokens: int | None = None`: the result and the tokens that a reported Job left in the record of its item. `None` means that the caller reports no Job.
- `_CLI_ERROR_LINE: Final[re.Pattern[str]] = re.compile(r"^✗ [A-Z][A-Z0-9_]*: ", re.MULTILINE)`. It ignores no case, because the CLI prints the error code in capitals. A line such as `✗ Failed: ...` is no error line with a code.
- `_start_failed(evidence)` gives the class when `evidence.result == ""`, `evidence.tokens == 0` and `_CLI_ERROR_LINE` matches `evidence.text`. The report of the round puts the log of the Job into `text`, so the rule does not read `log`.
- `classify_failure` reads the end of the pod, then a refused tool, then `_CAUSE_RULES`, then `_start_failed`, then `_CHECK_RULES`.

A cause that an earlier rule finds, such as an out-of-memory kill or a network failure, keeps its class, because that cause says more. The new rule comes before `_CHECK_RULES`, because no check of the item ran in such a Job. A hook log with a real mypy or pyright failure has no error line with a code, so it keeps `types`.

`grep -rn "classify_failure(" src/devops_cli --include='*.py'` finds 14 call sites outside the definition. Only `_failure_of` of the implement round supplies the two fields, so the other 13 keep their classes.

### Decision 2: the error line is the last line of a pod log

`_delegate` in `src/devops_cli/main.py` calls `_print_unexpected_traceback` before `print_error`. Today the order is the reverse: in a cluster pod, the traceback follows the error line. A real traceback of an implement run has more than 150 lines, and the round reads only the last 40 lines of a log (`CONST_ROADMAP_IMPLEMENT_JOB_LOG_LINES`). So the round does not see the error line, and the rule of Decision 1 does not match. A workstation prints no traceback, so its output does not change.

### Decision 3: the evidence of the report

The report of the implement round is the one caller that knows the result and the tokens of a Job:

- The new helper `_new_tokens(item)` holds the count of the tokens that the Job added, which `_report` calculates today.
- `_report` calls it one time, before `service_release`. That write sets `implement.spend_counted` to the spend of the record, so a later read of the item gives 0 for a Job that spent tokens.
- `_failure_of` gets the keyword `tokens: int` and gives `result=_record(item, ImplementRecordKey.RESULT) or ""` and `tokens=tokens` to `FailureEvidence`. `_report` passes the same count in both of its calls.
- A stop that the runner wrote has its class on record, and `_failure_of` returns that class. So such a stop never gets the new class.

### Decision 4: the hold in the record of the failures in a row

`src/devops_cli/roadmap/state_stores.py` replaces the pair of class and count with one frozen dataclass:

```python
@dataclass(frozen=True)
class ConsecutiveFailure:
    failure_class: Annotated[str, Field(alias="class")]
    count: int
    last_at: AwareDatetime | None = None
    hold_since: AwareDatetime | None = None
    job_digest: str = ""
```

`read_consecutive_failure(client, repo) -> ConsecutiveFailure | None` and `write_consecutive_failure(client, repo, record)` read and write it as one JSON object through a pydantic `TypeAdapter`. A record of an earlier release holds only `class` and `count`. It reads as a record with no times and no digest, so it holds nothing. An earlier release reads `class` and `count` of a new record, so a rollback works.

`src/devops_cli/roadmap/implement/consecutive_failures.py`:

- `failed(repo, failure_class, *, tokens=0, job_digest="", at=None) -> int` writes the class, the count as today, `last_at` (`at` or now), the digest and `hold_since`.
- `hold_since` follows three rules, in this order. A Job with `tokens > 0` has none. A Job with 0 tokens keeps the `hold_since` of the record, whatever its class. With no hold on record, the hold begins at `last_at` when the class is `job_start_failed` and the count is `CONST_ROADMAP_IMPLEMENT_START_FAILURE_STOPS` or more.
- `delivered(repo)` clears the record as today, and with it the hold.
- `hold(repo) -> ImplementHold | None` returns `ImplementHold(since, last_at, job_digest)`, or None when the lane is not held. It holds no class and no count. The cause is always `job_start_failed`, and the count is that of the last class, which can be another class.
- `hold_refuses(hold, *, digest, now) -> bool` is a pure function. It gives False when both digests are known and differ, and False when `now - hold.last_at` is `CONST_ROADMAP_IMPLEMENT_START_FAILURE_HOLD_SECONDS` or more. Else it gives True, also when one of the digests is not known.

`_emit_implement_metrics` is the one caller of `failed`. It gives `tokens=new_tokens` and the digest on record. A process with no `roadmap.state.url` keeps the hold in memory only, because the local file keeps its format of class and count.

### Decision 5: one limit of the lane

The new function `_lane_limit(api, repo) -> int` in `implement_submit.py` gives the most implement Jobs of the repository that may run at one time:

- With no hold, it gives `roadmap.implement.max_parallel_jobs`. It makes no request to the cluster.
- With a hold, it sends the gauge of Decision 8 and reads the digest of the runner image. When `hold_refuses` gives False, the limit is 1.
- Else it logs one INFO line (`implement_held`) with the repository, the start time and the cause, and the limit is 0.

`run_implement_round` reads the limit one time, after the report of the ended Jobs, where it used the setting. The code after that line does not change. So the limit applies in both places that count the free slots, and a held lane returns `waiting=True` before the round plans an item. No write reaches an item that is due.

The limit counts the running Jobs. So one test Job runs at a time, also when two items are due and `roadmap.implement.max_parallel_jobs` is 2. A Job that started before the hold counts too: the test Job waits for its end. The value is read before the second list of the running Jobs. So a test Job that ends between the two lists frees 1 slot of 1, and never 1 of 2.

The report of a test Job comes before `_lane_limit` in the round. A failure with 0 tokens writes `last_at` and the digest of the new image, so the limit is 0 again in the same round.

### Decision 6: the digest of a created Job

`_create` writes `ImplementRecordKey.JOB_DIGEST: _runner_digest(jobs)`, where it writes None today. `_runner_digest` returns `jobs.template_digest(RUNNER_TEMPLATE)`, the call that the release roll makes. The release pins the images `service`, `runner` and `mcp-server` by one `spec.source.kustomize.images` entry, and the implement WorkflowTemplate runs the image `runner`. So the digest of CronJob `devops-cli-runner` is the digest of the image of the implement Jobs.

A `ClusterJobError` of the read gives a warning and None. The living spec and the test `test_a_missing_cronjob_does_not_block_creating_an_implement_workflow` say that a missing CronJob stops no create. A hold then waits for its hour, because `hold_refuses` cannot show that the image changed. The report already names a recorded digest in its comment.

### Decision 7: a Job that failed at its start is no attempt

In `_report`, for the class `job_start_failed` while the item has a continuation left (`_start_continuation`, with `next_continuation` of `src/devops_cli/roadmap/stop_clear.py`):

- `_release_marks` gives back the attempt: `implement.attempts` gets the number of the attempt minus 1. The first attempt gives `0`, because the record cannot show that the key was absent before. `current_attempt` reads both in the same way. The other marks do not change, so `implement.skips` goes as at each other end of a Job.
- When the item settles as a stop, the round writes the Status with `StatusFacts(plan_merged=plan_merged(item, planned))`. So a Staged item goes back to Ready and a Planned item to Planned. The round writes no `implement.stopped` and no `implement.failure`, and it adds 1 to `implement.continuations`. A closed item gets no Status, as today. An item that changed during the report does not settle as a stop, and the existing branch reads its class again. So a stop that the runner wrote in that time keeps its class.
- The comment names the class, says that the Job is no attempt, and names the count that holds the lane (`implement_job_report_start_failed`).
- `devops_cli_service_implement_jobs_total` and `devops_cli_service_implement_failures_total` count the Job as today, and `failed` writes the record of Decision 4.
- The round writes no result line (`_report_result_line`), because that line is the record of an attempt. The line `implement attempt:` of `log_implement_attempt` stays, with the class.

With no continuation left, the Job is a stop: Blocked, `implement.stopped` `job`, the class in `implement.failure`, and the result line. Without this bound, a probe with one faulty item gave 12 Jobs in a row on that item, and the second due item never ran. A new limit only for start failures was refused: the existing setting already means "Jobs that the Service starts again by itself for one item".

### Decision 8: what a person and an alert can see

- The gauge `devops_cli_service_implement_hold_start_timestamp_seconds` (instrument `SERVICE_IMPLEMENT_HOLD_START_TIMESTAMP`, unit `s`, labels `repo` and `class`) holds the start time of the hold in Unix seconds. The name follows the other `*_timestamp_seconds` gauges. `_lane_limit` is the one place that sends it, and only for a held lane. A sample of 0 for each other lane would add 9 series to a sweep pod. The worst pod already has 149 of the 150 series that `docs/TELEMETRY.md` allows.
- `Explanation` gains `implement_hold: ImplementHold | None = None`. `explain_item` fills it for an open item from `get_consecutive_failures().hold(repo)`. `render_explanation` prints `MESSAGES.roadmap.explain_implement_hold` after the lines of the jobs: `Implement lane of the repository: held since <time>, cause job_start_failed.` It prints no line with no hold.
- The verdict of an item in `devops roadmap explain` does not change, because the hold is a state of the lane and not of the item.
- A process with no `roadmap.state.url` sees no hold, and the help of the command says where the hold comes from. When `roadmap.state.url` is set and the store does not answer, the command fails with `SharedStateUnavailableError`, as each other read of that store does.

### Decision 9: constants, not settings

`src/devops_cli/config/constants.py` gains `CONST_ROADMAP_IMPLEMENT_START_FAILURE_STOPS = 3` and `CONST_ROADMAP_IMPLEMENT_START_FAILURE_HOLD_SECONDS = 3600`. The count is the threshold of the alert `RoadmapServiceImplementConsecutiveFailures`, so the alert fires when a hold begins. The registry `LIMITS` of `tests/roadmap/test_roadmap_limit_classes.py` gets both names with the class `kept`.

## Risks / Trade-offs

- **A crash after a model call can get the class.** The runner writes `implement.spend` only together with `implement.result`, in the phase `publish`. So a Job that made a model call and then failed with an unexpected error, before that write, also shows no result and 0 tokens. The hold and the continuations of the item limit such Jobs: the item is Blocked after `roadmap.implement.continuations_per_item` of them. A record of the spend at a crash would close this gap, and it needs an issue of its own.
- **A fault of the whole lane blocks some items.** Each item that takes test Jobs uses its continuations, and then it is Blocked. A fault of 8 hours blocks about 2 to 4 items, not the 23 of 2026-12-14. Each of them needs one `implement: retry` comment.
- **A failure of another class keeps the hold.** An out-of-memory kill or an eviction of a test Job also records 0 tokens, so the hold lasts 1 more hour.
- **A Job with the result `yielded` ends the hold.** `delivered` clears the record for each Job with no failure class, as today. If the fault is still there, 3 more Jobs start before the next hold.
- **Two images.** A release that pins the WorkflowTemplate and the CronJob to different digests could start a test Job on the old image. The one kustomize entry prevents this.
- **Reads.** A round adds one read of the record in Valkey, and one read of the CronJob for a held lane and for each create.

## Open Questions

None.

## Rejected alternatives

- **Keep `ci_infra` and only narrow the check rules.** The issue asks for a class of its own, and the hold needs one class to count. A narrower `\bpyright\b` leaves the same fault for each other tool name in a warning.
- **A check of the hold in `_create`, with an exception that the create loop catches.** The check runs for each item, so a hold that allows a test Job allows one for each free slot of the round. A later round adds one more while the first test Job runs. It also needs a new exception class, a catch and a `break`, and `_submit_selected_targets` is already at the complexity limit of 10.
- **A count of the free slots in a helper, `_lane_slots`, in place of a limit.** The round counts the slots in two places. The helper must then run two times, or the round plans an item for a lane that cannot take it.
- **A longer tail of the log, in place of the order of Decision 2.** A traceback has no fixed length, and the comment on the item shows the tail.
- **A guard on the required checks of `main`.** The checks were green on all 14 commits of `main` in that night, so the guard would have started all 23 Jobs.
- **A second store for the hold.** The count is already in the record of the failures in a row. A second key needs its own write order and can disagree with the count.
- **A library circuit breaker.** `pybreaker` (https://deps.dev/pypi/pybreaker) keeps its state in one process. The report and the next round run in different pods, and the state is in Valkey.
- **Block the item and ask for `implement: retry`.** That is the behavior of a stop today, and the issue removes it for this class: 23 items would need 23 comments.
- **A setting for the count and the hour.** The limit of skipped Jobs in a row is a constant too (`CONST_ROADMAP_IMPLEMENT_FREE_SKIPS`), because no operator tunes it.
