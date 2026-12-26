# Design

## Context

See `proposal.md` for the motivation.

`run_agent` (`src/devops_cli/roadmap/phases/agent.py:618`) builds one `_Conversation`
(`:661-667`), whose `usage` is the `RunUsage` that `agent.run_sync` adds each completed request
to, and runs `_checked` (`:563-615`) inside `attempt_context` (`:670-676`). The final report copies
the spend of the conversation into `AgentReport.spend` (`:677-685`).

`_Conversation.turn` (`:424-482`) turns `RunTimedOut`, `UsageLimitExceeded`,
`UnexpectedModelBehavior`, `ModelAPIError`, `WorkspaceError` and `OSError` into a `_Turn` with a
reason and a class. An error of another type, such as a `RuntimeError` of a model or a step of the
checkout, leaves `run_agent` as an exception. `_agent_outcome`
(`src/devops_cli/roadmap/implement/implement_phases.py:527-582`) re-raises `AICredentialsError`,
`GitHubUnauthenticatedError` and `ServiceStoppingError` (`:567-568`) and turns a `DevOpsCLIError`,
an `AIClientError` or a `subprocess.TimeoutExpired` into a stop with an empty `report` (`:569-570`).
In both cases the spend of the model calls of the run reaches no write, because the agent phase
writes only `outcome.json` (`:585-596`), the Workflow runs `publish` only when the step `agent`
exits 0 (`k8s/devops/workflowtemplate-roadmap-implement.yaml:119-124`), and `publish` writes
`implement.spend` only through `RunReport` (`src/devops_cli/roadmap/implement/implement_report.py:153-164`,
`:246-253`, `:352-366`).

A Job that ends with no result, 0 tokens and an error line of the CLI gets the class
`job_start_failed` (`src/devops_cli/roadmap/failure.py:526-533`), and 3 Jobs of that class in a row
begin the hold of the implement lane (`src/devops_cli/roadmap/implement/consecutive_failures.py:75-88`,
`CONST_ROADMAP_IMPLEMENT_START_FAILURE_STOPS` is 3 and `CONST_ROADMAP_IMPLEMENT_START_FAILURE_HOLD_SECONDS`
is 3600 in `src/devops_cli/config/constants.py:4394-4395`).

## Goals / Non-Goals

**Goals:**

- `run_agent` returns an `AgentReport` with the spend of the completed model requests when an error
  that it does not handle ends the run after at least one completed model request. The report keeps
  the failure class and the error name that a stop of the same error had before.
- The record of the item holds `implement.spend` with those tokens after `publish`, with
  `implement.result` `stopped`, the class in `implement.failure` and the error name in
  `implement.stop_error`.
- An unexpected error before the first completed model request still raises, so the Job keeps no
  result, no spend, the class `job_start_failed` and 0 tokens, and the lane hold counts it.
- A Job with recorded spend and no result gets a class other than `job_start_failed`, and 3 such
  Jobs in a row hold no lane.

**Non-Goals:**

- Change `failure.py`, `implement_submit.py`, `consecutive_failures.py` or the Workflow.
- Read tokens from the Job log.
- Add a partial-spend file or a new outcome format of the run folder.
- Change the class that a stop written by the runner records for the other error paths of the run.
- Add a `last_message` to the crash report; the conversation's last text is not read after the
  error, and the stop comment shows its `last_message` line as empty.

## Decisions

### Catch the error in `run_agent` and return the report

Add a handler around the call of `_checked` in `run_agent` (`agent.py:671-676`), inside the block
of `attempt_context`, so that the final copy at `:677-685` still adds the warnings, the spend and
the tool statistics. The handler calls `_crash_report(exc)`, which gives

```python
AgentReport(reason=f"{error}: {bounded_text(str(exc))}", failure=failure, error=error)
```

and the function falls through to the existing `report.model_copy(update=...)` at `:677-685`. The
form of `reason` is the one that `turn` uses for an error of the workspace (`agent.py:459-461`), and
`RunReport.stop` and `read_implement_outcome` mask each text again
(`implement_report.py:301-302`, `implement_phases.py:614-632`).

`_agent_outcome` gave a `DevOpsCLIError`, an `AIClientError` and a `subprocess.TimeoutExpired` to
`_error_stop` before this change. That stop has the class `refused_tool` for a `SecurityError`
(#5887), else the class that `classify_failure` gives to the text, and it holds the class name of the
error (#9275). These errors now end in the report, so `_crash_report` gives the same class, and
`AgentReport.error` carries the name to `StopFacts.error`. A fixed class `ci_infra` would lose the
action `wait` of a refused command and the class `timeout` of a late one. An error with no other
match, such as a `RuntimeError`, gets `ci_infra` (`failure.py:558`), with the action `retry`. The
round reads the class from `implement.failure` (`implement_submit.py:330-335`).

`main.py` wrote the traceback of an error that no command handled. The report ends that error, so
`_crash_report` writes the traceback as one ERROR record for an error that is no `DevOpsCLIError`
and no `subprocess.TimeoutExpired`. Those two left no traceback before and leave none now. The
logger of the module is in `_LINE_LOGGERS` of `job_result.py`, so the masked record is a line of the
pod log, where `main.py` wrote the traceback before (#9842).

The handler holds the `except (AICredentialsError, GitHubUnauthenticatedError, ServiceStoppingError)`
clause first, so those three errors still raise as they do now (`implement_phases.py:567-568`), and
then `except Exception`. Ruff needs no `noqa` there, because the handler raises the error again in
one of its branches.

### Raise the error again when no model request completed

The handler raises the same error when `conversation.usage.requests == 0`. In that case the run has
no token to record, and `_agent_outcome` keeps its present handling of the error: an unexpected
error ends the agent container with no `outcome.json`, so the round reads a Job with no result, no
spend and an error line of the CLI, and gives it `job_start_failed` (`failure.py:526-533`). A test
on pydantic-ai 2.83.0 confirmed that `RunUsage.requests` counts a request only when that request
completed; a model that raised on its first request left `requests=0`.

### No change to the classifier, the round or the hold

`_start_failed` requires `evidence.result == ""` and `evidence.tokens == 0`
(`failure.py:530`), and the round passes the new tokens of the record into the evidence
(`implement_submit.py:519-529`). `_hold_since` returns no hold start time for a failure with more
than 0 tokens (`consecutive_failures.py:80-81`). So a Job with recorded spend and no result gets
the class of its log, and 3 such Jobs in a row hold no lane. The changes of
`implement_submit.py`, `failure.py` and `consecutive_failures.py` that an earlier draft of this
plan named would add nothing that the code does not do.

### The shared runner also covers the fix-checks agent phase

`run_agent` is the agent of the fix-checks phase too (`src/devops_cli/roadmap/steps/fix_checks_phases.py:429`).
`_outcome` there already reads `report.spend` and `report.failure`
(`fix_checks_phases.py:374-393`), so a crash after a model call gives that phase an outcome with
the tokens and the class instead of an exception. No fix-checks code changes; the requirement in
`roadmap-implement-job/agent` describes the runner that both phases call.

The number of fix-checks attempts changes. Before, the exception gave the outcome `error` with no
class, and the unit ended after that attempt. Now the outcome is `failed` with a class. A class whose
action is `retry`, such as `ci_infra`, `provider` or `timeout`, makes the round lost (`is_lost`,
#11284), so the unit gets up to `roadmap.implement.continuations_per_item` more attempts, as for each
other cause outside the pull request. `refused_tool` still ends the unit.

### Tests

- `tests/roadmap/phases/test_roadmap_phase_agent.py`: `run_agent` with `ModelScript(tool_call("shell", command="ls"), RuntimeError("boom"))`
  gives a report with a reason, `FailureClass.CI_INFRA` and `spend.input_tokens > 0` and
  `spend.output_tokens > 0`; a refused command, a late command and an error of the text keep their
  classes; only an error that is no `DevOpsCLIError` logs its traceback; a model that raises on its first request raises from `run_agent`; a
  second request that makes the model refuse the key raises `AICredentialsError`.
- `tests/roadmap/implement/test_roadmap_implement_phases.py`: with the `JobWorld` helpers `_prepare`,
  `_agent` and `_publish` (`:60-87`), a run whose agent makes one model call and then ends with an
  unexpected error writes `implement.spend` with those tokens, `implement.result` `stopped` and
  `implement.failure` `ci_infra` to the record of the item.
- `tests/roadmap/implement/test_roadmap_implement_submit.py`: the round of an ended Job whose record
  holds `implement.spend` with tokens and no `implement.result`, and whose log holds the line of a
  tool call and an error line of the CLI, records `implement.failure` `ci_infra`; 3 such Jobs in a
  row leave the lane unheld; a failed Job with no spend and an error line of the CLI keeps
  `job_start_failed`, 0 tokens and the hold.

## Rejected alternatives

- **Make the Workflow run `publish` after a failed `agent` step and read a partial spend file.**
  The steps `prepare`, `agent` and `publish` run in order and `publish` runs only when `agent`
  exits 0 (`k8s/devops/workflowtemplate-roadmap-implement.yaml:119-124`). This needs a new
  Workflow path (`onExit`, a conditional step or `continueOn`) and a new partial-output format,
  while the agent can already return its spend in `outcome.json`
  (`implement_phases.py:585-596`).
- **Write `implement.spend` after each model call.** The agent container holds no App key and no
  store: `_implement_phase` calls `require_agent_runner` and reads no store for the agent phase
  (`src/devops_cli/commands/roadmap_jobs.py:1294-1306`), as ADR 0061 requires. It would also add a
  record write to each model request.
- **Read the tokens from the Job log.** The issue forbids this method, and the log holds one line
  for each tool call and no token count (`agent.py:209-224`).
- **Add a failure class for a crash.** `FailureClass.CI_INFRA` already classifies an error outside
  the item's code as a retry (`failure.py:182`, `:558`), and a new value changes the metric labels
  and the comment text for no new behavior.
- **Put the handler in `_agent_outcome` instead of `run_agent`.** `_agent_outcome`
  (`implement_phases.py:527`) holds no conversation and no usage; only `run_agent` does
  (`agent.py:661-685`). A handler there would also miss the fix-checks agent phase, which calls
  `run_agent` directly (`fix_checks_phases.py:429`).

## Risks / Trade-offs

- **The stop comment of a crash holds no last message of the agent.** The conversation's last text
  is not read after the error. The reason, the class and the spend are on the record, and
  `implement.stop_step` is `agent`.
- **A crash after a model call is now a stop of the item, not a retried start failure.** The item
  goes to Blocked with the class `ci_infra` and the action `retry` in its comment
  (`implement_report.py:293-366`), as a stop of the same class from a timeout already does.
- **An error before the first model call keeps its old handling, including the hold.** That is the
  wanted behavior: a Job that never reached the model gives no spend to record.

## Migration Plan

No data migration. Rolling back removes the handler in `run_agent`; a Job that crashes after a model
call then records no spend again.

## Open Questions

- Whether the stop of a crash should name the number of model requests of the run in the item
  comment. This change leaves the comment of a stop as it is.
