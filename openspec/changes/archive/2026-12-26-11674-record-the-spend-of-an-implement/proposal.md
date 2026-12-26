# Proposal: Record the spend of an implement run that crashes

## Why

Issue #11674 reports that an implement Job that makes model calls and then ends with an unexpected
error records no spend. The runner writes `implement.spend` only in the phase `publish`, together
with `implement.result` (`src/devops_cli/roadmap/implement/implement_report.py:157-164`). The agent
phase holds no App key and no store, so it cannot write the record itself. An unexpected error
ends the `agent` container with a nonzero status, the Workflow step `publish` does not run, and the
record keeps no result and no spend.

The round then reads 0 tokens for the Job. `_start_failed`
(`src/devops_cli/roadmap/failure.py:526-533`) gives the class `job_start_failed` to a Job with no
result, 0 tokens and an error line of the CLI, and 3 such Jobs in a row begin the hold of the
implement lane of the repository, which stops the other items for up to 1 hour
(`src/devops_cli/roadmap/implement/consecutive_failures.py:75-88`). The tokens of the crashed Job
are also missing from the spend of the item. The issue #11389 (closed) put the hold in place and
named this gap in its risks.

## What Changes

- In `src/devops_cli/roadmap/phases/agent.py`, `run_agent` catches the error of the conversation
  and returns an `AgentReport` that holds the spend of the model calls made so far, the failure class
  and the class name of the error when at least one model request completed. The class is the one that
  a stop of the same error had before; an error that no rule matches gets `ci_infra`. An error that is
  no `DevOpsCLIError` leaves its traceback in the log. The agent phase then writes the stop to
  `outcome.json`, exits 0, and the Workflow runs `publish`, which writes `implement.spend` with the
  stop through `RunReport` (`implement_report.py:153-164` and `:352-366`).
- An unexpected error before the first completed model request is raised again, so the Job keeps
  no result, no spend, and the class `job_start_failed` with 0 tokens.
- `AICredentialsError`, `GitHubUnauthenticatedError` and `ServiceStoppingError` are raised again
  as they are now (`src/devops_cli/roadmap/implement/implement_phases.py:567-568`).
- `_agent_outcome` (`src/devops_cli/roadmap/implement/implement_phases.py`) gives the error name of
  the report to the stop.
- No change to `src/devops_cli/roadmap/failure.py`, `src/devops_cli/roadmap/implement/implement_submit.py`
  or `src/devops_cli/roadmap/implement/consecutive_failures.py`: the classifier already requires an
  empty result and 0 tokens for `job_start_failed`, and a failure with more than 0 tokens already
  ends the hold.
- Tests of the runner in `tests/roadmap/phases/test_roadmap_phase_agent.py`, of the two phases in
  `tests/roadmap/implement/test_roadmap_implement_phases.py`, and of the round in
  `tests/roadmap/implement/test_roadmap_implement_submit.py`.

The change alters the behavior of the implement runner, of the record it writes and of the round
that reports its Job, so it carries a spec delta.

The change fits one pull request.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `roadmap-implement-job/agent`: the agent runner returns a stop report with the spend of the
  model calls made so far after an unexpected error, and raises an error that comes before the
  first completed model call.
- `roadmap-implement-job/record`: the implement run records `implement.spend` for an agent crash
  after a model call, and the round gives such a Job its recorded class and holds no lane for it.

## Impact

- Code: `src/devops_cli/roadmap/phases/agent.py` (one error path in `run_agent`),
  `src/devops_cli/roadmap/implement/implement_phases.py` (the error name of the stop) and one message
  in `src/devops_cli/lang/en/messages.py`.
- Documentation: `docs/ROADMAP_WORKFLOW.md`, the class `job_start_failed`.
- Tests: `tests/roadmap/phases/test_roadmap_phase_agent.py`,
  `tests/roadmap/implement/test_roadmap_implement_phases.py`,
  `tests/roadmap/implement/test_roadmap_implement_submit.py`.
- Specification: the deltas `specs/roadmap-implement-job/agent/spec.md` and
  `specs/roadmap-implement-job/record/spec.md`.
- The fix-checks agent phase shares `run_agent` (`src/devops_cli/roadmap/steps/fix_checks_phases.py:429`),
  so its outcome also holds the tokens and the class of such a crash
  (`fix_checks_phases.py:374-393`).
- No new dependency, setting, command, manifest or Workflow step. The change deletes no
  internal code.

## Feasibility

**Premise verdict:** holds

Confirmed on 2026-12-25 against this checkout at `7fe6eff25` for `origin/main` `bbd045501`, with
`devops-cli` 0.428.7, `pydantic-ai` 2.83.0 and `openspec` 2.4.2:

- `src/devops_cli/roadmap/implement/implement_report.py:157-164` writes `implement.spend` only in
  `_run_marks`, which `end_drafted` (`:246-253`) and `stop` (`:352-366`) call from the phase
  `publish`. The agent phase writes only `outcome.json`
  (`src/devops_cli/roadmap/implement/implement_phases.py:585-596`) and reads no store.
- `k8s/devops/workflowtemplate-roadmap-implement.yaml:119-124` runs the steps `prepare`, `agent`
  and `publish` in that order, so a nonzero exit of `agent` runs no `publish`.
- `src/devops_cli/roadmap/phases/agent.py:670-676` runs `_checked` with no handler, and
  `_Conversation.turn` (`:424-482`) catches only `RunTimedOut`, `UsageLimitExceeded`,
  `UnexpectedModelBehavior`, `ModelAPIError`, `WorkspaceError` and `OSError`. An error of another
  type ends the run with no `AgentReport`. `_agent_outcome`
  (`src/devops_cli/roadmap/implement/implement_phases.py:567-570`) raises such an error on and
  returns a stop with an empty `report` for a `DevOpsCLIError`, an `AIClientError` or a
  `subprocess.TimeoutExpired`, so the spend of the run reaches no write in either case.
- A probe on the installed `pydantic-ai` 2.83.0 ran an agent with a scripted model that answered a
  tool call and raised `RuntimeError` on the next request: the error propagated and the `RunUsage`
  that the run had been given held `requests=1 input_tokens=51 output_tokens=2`. `run_agent`
  already reads that usage through `_Conversation.spend` (`agent.py:484-490`), and the timeouts and
  the usage limits of the run use it after an exception (`:443-449`, `:677-685`).
- `src/devops_cli/roadmap/failure.py:526-533` returns `job_start_failed` only when
  `evidence.result == ""` and `evidence.tokens == 0`, and
  `src/devops_cli/roadmap/implement/consecutive_failures.py:80-81` ends a hold for a failure with
  more than 0 tokens. `src/devops_cli/roadmap/implement/implement_submit.py:519-529` passes the new
  tokens of the record into `_failure_of`.
- The read-only snapshot holds `issues/11674.json` with `state: open` and `status/ready`, and
  `issues/11389.json` with `state: closed`. No pull request in the snapshot names either number.

## Existing Tool Considered

The alternatives check in the body of #11674 records verdict `none` with `Tool: none found` on
2026-12-25. No open, maintained tool or library writes the project's own implement spend to the
item record when the process crashes; the record is a mark of the item in the project store, and
the fix belongs in the project's own implement runner. Written cost: about 20,000 tokens to build,
about 5,000 tokens to keep, about 10,000 tokens to fix, and about 2 hours of elapsed time. Internal
code deleted: none; the change adds one error path in `run_agent`.
