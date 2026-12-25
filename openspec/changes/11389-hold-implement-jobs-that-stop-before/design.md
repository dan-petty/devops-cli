# Design

## Context

An implement Job that stops before its first model call leaves the item Blocked with the class of the check tools named in its log, and the round of the next sweep starts another Job for the next item of the same repository (#11389). The class comes from `classify_failure` (`src/devops_cli/roadmap/failure.py:469-487`), which reads the text and `_CHECK_RULES` (`failure.py:401-415`) before anything else; the log of 2026-12-14 held a warning that quotes a source line of pydantic-ai with `# pyright: ignore[...]`, so the rule `\bpyright\b` gave `types` and the action `repair`.

The Service already keeps the number of stops in a row per class in the Valkey field `consecutive` of `roadmap:v1:failures:<owner>/<name>` (`src/devops_cli/roadmap/state_stores.py:440-467`) and turns it into the gauge `devops_cli_service_implement_consecutive_failures` and the alert `RoadmapServiceImplementConsecutiveFailures` (`docs/CLUSTER.md:148`). The create path of the round, `_create` (`src/devops_cli/roadmap/implement/implement_submit.py:764-825`), refuses a Job only for the memory fit beside `require_fit` (`src/devops_cli/roadmap/implement/memory_fit.py:73-83`, built by #10655, closed as completed) and for the maintenance pause.

## Goals / Non-Goals

Goals:

- One class, `job_start_failed`, for a Job that stops before its first model call, with the action `retry`, whatever names the log holds.
- A hold of the implement lane of one repository after 3 such stops in a row, which the row prints and `devops roadmap explain` shows with its cause and its start time.
- One test Job when the runner image changes or 1 hour after the last stop, and the end of the hold when that Job makes a model call.
- Such a stop counts no attempt of its item and does not block the item.

Non-goals:

- No guard that reads the required checks of `main`. The issue says the red `main` of #10639 (closed as completed) was not the cause: the three required checks were green on all 14 commits of `main` in that night.
- No change to the stage, review or fix-checks lanes beyond the class they get from the rule in Decisions 1 and 2.
- No new store, no new dependency, no new setting.

## Decisions

### Decision 1: the class `job_start_failed`, before the check rules

`src/devops_cli/roadmap/failure.py`:

- `FailureClass.JOB_START_FAILED = "job_start_failed"` in the enum, with the docstring of the family line (`failure.py:86-156`).
- `ACTION_BY_CLASS[FailureClass.JOB_START_FAILED] = FailureAction.RETRY` (`failure.py:162-222`), so `action_for` gives `retry`.
- `RETRY_AFTER[FailureClass.JOB_START_FAILED] = timedelta(hours=1)` (`failure.py:229-243`), the wait of the stage and refine lanes for this class. Without the entry `retry_after` falls back to the `ci_infra` wait, also 1 hour; the entry states the wait and keeps the fallback out of the table's meaning.
- `_CLI_ERROR_LINE: Final[re.Pattern[str]] = re.compile(r"^✗ [A-Z][A-Z0-9_]*: ", re.MULTILINE)`. It holds no `re.IGNORECASE`: the CLI prints the error code in capitals (`src/devops_cli/exceptions/base.py:47-48`, `src/devops_cli/main.py:159`), and a mixed-case line such as `✗ Failed: ...` is not an error of the CLI. The pattern reads the line that `print_error` writes (`src/devops_cli/output/console.py:360`, `src/devops_cli/main.py:435`).
- `classify_failure` (`failure.py:469-487`) reads `_CAUSE_RULES`, then the new rule, then `_CHECK_RULES`. The new rule returns `JOB_START_FAILED` when `evidence.tokens == 0`, `evidence.result == ""`, both supplied and not `None`, and `_CLI_ERROR_LINE` matches `evidence.text` or `evidence.log`. A caller that leaves `tokens` or `result` at `None` does not match the rule and keeps its class. A cause that the pod reports (`_CAUSE_RULES`: OOM, image pull, quota) keeps its class, because that cause names what happened to the Job.

The rule comes before `_CHECK_RULES` so the names of the check tools in the log no longer decide the class. A hook log with a real mypy or pyright failure has no error line of the CLI and, in the runner, has `result` set (Decision 2), so it keeps `types` through `_CHECK_RULES`.

### Decision 2: the evidence of a Job that spent no token

`FailureEvidence` (`failure.py:282-320`) gains `result: str | None = None` and `tokens: int | None = None`, documented as the result the Job recorded and the tokens the Job spent since its start. `None` means that the caller did not supply the value, so the rule for `job_start_failed` does not match it. The empty string and 0 mean that the Job recorded no result and spent no token.

The one caller that knows both values is the report of the implement round:

- `_report` (`implement_submit.py:436-560`, the evidence at `469`, the token count at `509`) builds the evidence through `_failure_of` (`implement_submit.py:314-345`). Move the computation of `new_tokens` (`implement_submit.py:509`) above the call and pass `result=_record(item, ImplementRecordKey.RESULT) or ""` and `tokens=new_tokens` into `_failure_of`, which puts them into `FailureEvidence`.
- `implement_report.stop` (`src/devops_cli/roadmap/implement/implement_report.py:303`) passes `result=ImplementResult.STOPPED.value` and leaves `tokens=None`, so the class of a stop that the runner writes never comes from the new rule: a stop that the runner writes is an attempt.

The count of the call sites of `classify_failure` outside its definition, with `grep -rn "classify_failure(" src/devops_cli/ --include=*.py`, is 14 at the branch point. 5 of them pass only `check=`, so the new rule, which reads `text` and `log`, cannot change them. The other 9 pass text or a log and leave `result` and `tokens` at `None`, so the new rule cannot match them and each keeps its class.

### Decision 3: the hold in the consecutive failure record

`src/devops_cli/roadmap/state_stores.py` replaces the pair `(class, count)` with one frozen dataclass:

```
@dataclass(frozen=True)
class ConsecutiveFailure:
    failure_class: str
    count: int
    last_at: datetime | None = None     # the time of the last stop of this class in a row
    hold_since: datetime | None = None  # the time the hold began; None when the lane is not held
    job_digest: str = ""                # the runner image digest of the Job that stopped
```

`read_consecutive_failure` (`state_stores.py:440-455`) and `write_consecutive_failure` (`state_stores.py:458-467`) read and write the JSON object `{"class", "count", "last_at", "hold_since", "job_digest"}`, with the times as ISO 8601 in UTC and the two absent when None. A record written by an earlier release holds only `class` and `count`; it reads as a record with no times and no digest, so it counts a stop and holds nothing.

`src/devops_cli/roadmap/implement/consecutive_failures.py`:

- `failed(repo, failure_class, *, at: datetime | None = None, job_digest: str = "", tokens: int = 0)` writes the record: `count` as today, `last_at = at or datetime.now(UTC)`, `job_digest` of the caller. `tokens` is the count of tokens that the Job spent; more than 0 means that the Job made a model call. `hold_since` begins when `failure_class` is `JOB_START_FAILED` and `count` reaches `CONST_ROADMAP_IMPLEMENT_START_FAILURE_STOPS`. A stop of the same class keeps the `hold_since` of the record and moves `last_at` and `job_digest`. A stop with `tokens == 0` keeps an existing `hold_since`, also when the class is another class: it keeps `hold_since` and moves `last_at` and `job_digest`. A stop with `tokens > 0` clears `hold_since` and resets `count` for another class as today.
- `hold(repo) -> ImplementHold | None` reads the record and returns `ImplementHold(cause=FailureClass.JOB_START_FAILED, count, since, last_at, job_digest)` when `hold_since` is set, else None. `hold` reads through `active_state_client` (`state_stores.py:46-52`), so a workstation with no `roadmap.state.url` sees no hold.
- `hold_refuses(hold, *, digest, now) -> bool` is a pure function: False with no hold; False when `digest` and `hold.job_digest` are both set and differ (a new runner image, one test Job); False when `now - hold.last_at` is at least `CONST_ROADMAP_IMPLEMENT_START_FAILURE_HOLD_SECONDS` (1 hour, one test Job); True otherwise, including when one of the two digests is absent, because the lane then cannot show that the image changed.
- `delivered(repo)` ends the hold through the record itself: it clears the record as today. A `failed` with `tokens > 0` ends the hold: `hold_since` is None and the record holds the class and count as today.

The gauge `CONST_SERVICE_METRIC_IMPLEMENT_HOLD_SECONDS = "devops_cli_service_implement_hold_seconds"` (labels `repo` and `class`) is emitted where the consecutive gauge is emitted: the start time in Unix seconds while the lane is held, 0 when it is not. The Service's `/metrics` route serves only the 8 series of the Service pod (`docs/CLUSTER.md:55`); the row sends this gauge over OTLP like the consecutive gauge, so it appears in Prometheus under `job="roadmap-sweep"`.

### Decision 4: the refusal beside `require_fit`

`_create` (`implement_submit.py:764-825`) reads the digest of the runner image with `jobs.template_digest(RUNNER_TEMPLATE)` (`src/devops_cli/k8s/cluster_job_api.py:595-602`), the call that `release_roll.py:49` already makes. The release pins the `service`, `runner` and `mcp-server` images of Application `devops` by one `spec.source.kustomize.images` entry (`docs/CLUSTER.md:410`), and the implement WorkflowTemplate runs the `runner` image (`k8s/devops/workflowtemplate-roadmap-implement.yaml:149`), so the digest of the CronJob `devops-cli-runner` is the digest of the image the implement Jobs run.

The create path then:

1. Reads `get_consecutive_failures().hold(ref.key)`.
2. Raises `RoadmapImplementHeldError` (new, in `src/devops_cli/exceptions/roadmap.py`, subclass of `RoadmapImplementError` with `error_code = "ROADMAP_IMPLEMENT_HELD"`) when `hold_refuses(hold, digest=digest, now=now)` is True. This is before `service_claim`, so no record is written for the item and its Status stays as it is.
3. Writes `ImplementRecordKey.JOB_DIGEST: digest` in the marks (`implement_submit.py:784` held None). The report already reads that value (`implement_submit.py:478`) to name the digest in the comment, so the digest of the Job that stopped is at hand when the report writes the record.
4. Keeps `require_fit` and the creation as they are.

`_submit_selected_targets` (`implement_submit.py:981-1040`) catches `RoadmapImplementHeldError` around `_create_if_taken`, logs one INFO line (`implement_held`) that names the repository, the cause, the count and the start time, and breaks the loop: the lane of that repository is held for every item of it. A round runs for one repository (`run_implement_round(..., repo=...)`), so the round of another repository creates its Job as today. The refusal is not a `ClusterJobRefusedError`: that class names a refusal of the Kubernetes API (`src/devops_cli/roadmap/job_launcher.py:137`) and raises the alert `RoadmapServiceJobCreateRefused`.

`jobs.template_digest` raises `ClusterJobError` when the CronJob is missing; the raise comes before any write, as the docstring of `run_implement_round` already promises for a missing CronJob.

### Decision 5: one test Job, and the end of the hold

The hold ends through the record, with no extra flag:

- A test Job is created when the hold no longer refuses in `_create`. While it runs, no second Job starts: the round reports the Jobs that ended and then returns `waiting=True` when any Job of the repository is RUNNING, before it plans an item (`implement_submit.py:1068-1086`). The report of the test Job comes before the next plan of the round, so no second test Job starts in the same round.
- A model call of the test Job gives `new_tokens > 0`. The report either clears the record (`delivered`, no failure) or calls `failed` with `tokens=new_tokens > 0`, and both drop `hold_since`.
- A stop before a model call, of `JOB_START_FAILED` or of another class, gives `tokens == 0`. It keeps the hold and moves `last_at` and `job_digest` to the time and image of the test Job: the 1 hour starts again. The hold ends only after a model call or a delivery.
- A stop after a model call cannot start the hold: the new rule needs `tokens == 0` and `result == ""`, so the class comes from the cause and check rules, and `failed` with `tokens > 0` writes no `hold_since`.

### Decision 6: a stop before the first model call counts no attempt

In `_report` (`implement_submit.py:436-560`), when `failure is FailureClass.JOB_START_FAILED` and the Job left a stop or failed before a result, the round calls a helper `_report_start_failed` instead of the stop path:

- It writes `implement.job_state` as for every report and gives back the attempt: `ImplementRecordKey.ATTEMPTS` goes to the value before `_create` wrote `attempt` (`implement_submit.py:779-783`), absent when the value before was absent. `attempt_count` (`src/devops_cli/roadmap/checkout.py:215`) then names the same attempt as before the Job.
- It writes no `implement.stopped`, no `implement.result` and no `implement.skips`.
- It writes the Status back with `StatusFacts(plan_merged=plan_merged(item, planned))` when the item is In Progress for a Job before this one (`implement_submit.py:416-422`), the way `_report_skip` restores a skipped item: a Staged item goes back to `Ready` or `Planned`.
- It counts the class: `_emit_implement_metrics` adds 1 to `devops_cli_service_implement_failures_total` with `class="job_start_failed"` and the `ConsecutiveFailures.failed` of Decision 3 counts the stop and starts the hold.
- It writes the comment with `stopped=False` and adds one line (`implement_job_report_start_failed`) that names the class, that the item is not stopped and that the lane of the repository is held; `devops roadmap explain` names the hold in full.
- It writes no `roadmap job result:` line (`_report_result_line`), because that line is the attempt record of a Job; the round still writes its INFO line through `log_implement_attempt`.

### Decision 7: visibility

- `src/devops_cli/roadmap/explain.py`: `Explanation` gains `implement_hold: ImplementHold | None`, filled by `explain_item` from `get_consecutive_failures().hold(ref.key)` and rendered by `render_explanation` as the line `MESSAGES.roadmap.explain_implement_hold`: `Implement lane held since {started_at} (cause {failure_class}, {count} stops in a row)`. No line is printed when no hold exists. The module docstring (`explain.py:16-17`) says that the command reads no failures ledger; it gains the sentence that the command reads the hold record of Valkey when `roadmap.state.url` is set.
- `src/devops_cli/commands/roadmap_items.py:55` (`explain_cmd` docstring) names the hold line, so the generated reference shows it.
- The new messages go to `src/devops_cli/lang/en/messages.py`: `explain_implement_hold`, `implement_held`, `implement_job_report_start_failed`.

### Decision 8: constants, not settings

`src/devops_cli/config/constants.py` gains `CONST_ROADMAP_IMPLEMENT_START_FAILURE_STOPS = 3` and `CONST_ROADMAP_IMPLEMENT_START_FAILURE_HOLD_SECONDS = 3600`, and `CONST_SERVICE_METRIC_IMPLEMENT_HOLD_SECONDS`. The count 3 matches the threshold of the alert `RoadmapServiceImplementConsecutiveFailures` (`docs/CLUSTER.md:148`) and the existing count of skipped Jobs in a row (`CONST_ROADMAP_IMPLEMENT_FREE_SKIPS`, `constants.py:4375`). `tests/roadmap/test_roadmap_limit_classes.py` holds the registry of the `CONST_ROADMAP_` limits: the two new constants go into its `LIMITS` table with the row of the count of free skips as their group.

## Risks / Trade-offs

- A caller that needs the class `job_start_failed` must supply both `result` and `tokens`. A new report that supplies neither gets the class of the cause and check rules, as before. The count of the call sites, the 5 that pass only `check=` and the 9 that leave the two fields at `None` are in Decision 2; the probe is `grep -rn "classify_failure(" src/devops_cli/ --include=*.py` (14 lines).
- The digest of the CronJob `devops-cli-runner` stands for the image of the implement Jobs. A release that pinned the WorkflowTemplate image and the CronJob image to different digests would let a test Job run on the old image and keep the hold; the kustomize entry pins both.
- The hold reads Valkey on every create: one read of the record. The digest read is one read of the CronJob per create attempt, the same call the release roll makes.
- A record written before this change holds no digest, so the lane stays held until the 1 hour passes or a stop writes a digest. The first stop after the change writes the digest.

## Open Questions

- Which lane should hold first when a stop before the first model call repeats in the stage row? This change holds the implement lane only, as the issue asks. The stage row keeps its `retry` action and its 1 hour wait.

## Rejected alternatives

- **Keep `ci_infra` and only narrow the check rules.** The issue asks for a class of its own, and the hold needs one class to count. Narrowing `\bpyright\b` (`failure.py:404`) to skip a quotation leaves the same fault for any other tool name in a warning. Evidence: the probe of this checkout gives `types repair` with the warning and `ci_infra retry` without it.
- **A guard on the required checks of `main`.** The issue records that the checks were green on all 14 commits of `main` in that night, so such a guard would have started all 23 Jobs. #10639 (closed as completed) named the red `main` as the cause and is wrong on it.
- **A second store for the hold.** The count is already in the authoritative Valkey record `roadmap:v1:failures:<owner>/<name>` (`state_stores.py:440-467`), read fail-closed. A second key would need its own write order and could disagree with the count.
- **A library circuit breaker.** `pybreaker` (https://deps.dev/pypi/pybreaker) holds its state in one process; the report runs in the row and the refusal in a later round of another pod, and the state is in Valkey.
- **Refuse with `ClusterJobRefusedError`.** That error means the Kubernetes API or its admission policy refused the Job (`job_launcher.py:137`) and raises the alert `RoadmapServiceJobCreateRefused`; a hold is the Service's own decision.
- **Block the item and ask a person for `implement: retry`.** That is the behavior of a stop today, and the issue removes it for this class; 23 items would need 23 comments.
- **A setting for the count and the 1 hour.** The existing limit of skipped Jobs in a row is a constant (`CONST_ROADMAP_IMPLEMENT_FREE_SKIPS`, `constants.py:4375`) because no operator tunes it; a setting would add an environment variable, a schema field and a row in `docs/ENV_VARS.md` for a value that no run changes.
