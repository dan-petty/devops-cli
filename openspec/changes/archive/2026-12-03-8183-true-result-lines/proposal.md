# Proposal: #8183

## Why

The job grades read only the result lines. Four live cases write no line or a wrong one, so the grades of the new design cannot be trusted:

- The watch row stops the item of a draft that no actor takes (#8183). It writes a comment and the status, and no line. The last line of the item says `drafted`.
- A refused key ends a refine round at the first model call of its first item (#8184). The round writes no line: 166 error lines and 0 failed result lines in 6 hours.
- A fix-checks Job that a provider error ends writes `class=none infra=false` (#8188).
- The three-container stage Job writes `first_pass=false` on each line, and its agent phase writes no log line (#8205).

## What Changes

- The watch row writes one `stopped` line of `implement` with the class, the draft in `pull` and the name `row=watch`. The grade report takes one `drafted` line of that pull request out of the attempts for each such line, so one delivery counts once.
- A refine round that a refused key ends writes the error line of its item with the class `provider` or `spend_limit`, writes nothing to the item, and raises the error again.
- `AgentOutcome` gets a `failure` field. The agent phase of fix-checks writes the class of its run, and the step puts it in the key `class` of its result line. A `wait` has the class `ci_infra`. A Job with no result line gets the class of its end.
- `publish` of the stage Job writes `plan_calls=1` for one agent run. The agent phase writes one log line for each tool call and one line when an error stops the run, with the end, the type of the error and its HTTP status.

Part 1 of #8205 (the exit code of a skipped stage Job) is delivered by #8202.

## Capabilities

### Modified Capabilities

None. The contract is `docs/roadmap/job-success.md`, which the change corrects.

## Impact

- The job grade counts each delivery once, shows a refine outage as failed lines, and leaves a provider fault of fix-checks out of the ratio as infrastructure.
- A staged attempt with no fix round is a first pass.

## Feasibility

Each defect is in the code of `main` at v0.273.3: `_stop_unowned_draft` logs no line, `_refine_selected_candidates` raises before `_log_attempt`, `_outcome` of fix-checks has no class, and `_Publish.run` writes `plan_calls=outcome.requests`. Each test fails before its change.

## Existing Tool Considered

`observe_tool_calls` with its `seen` callback, `classify_failure` and `log_job_result` already exist, and the change uses them. Nothing new is built.

Left out: the count of model requests as `model_calls` on the stage line. `StageAttempt` has no such field, and it lives in `stage.py`, which #8039 changes.
