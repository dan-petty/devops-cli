# Proposal

## Why

`devops brain list --own-ids` in a repository that `service.repos` of the brain endpoint does not name gives the right error, and the endpoint counts it as `error`. The SLO `brain-mcp-availability` takes each `error` as an outage. With few read calls in a day, one such call can start the alert `BrainMcpAvailability`, as one wrong entry id did (#11802). `devops brain memory push` (#9696) will make this call for each run.

## What Changes

- The endpoint counts this call as `refused`. The text of the error does not change.
- `devops brain list --own-ids` exits 2 for such a repository when the process reads the store itself. A workstation that uses the endpoint gets exit code 1, as before.
- The module text of the brain index names the one read that raises an error in an outage.

## Capabilities

### Modified Capabilities

- `project-brain/endpoint`: a read of the own ids for a repository that the brain does not serve is a wrong argument.

## Impact

- Code: `src/devops_cli/roadmap/brain_service.py`, `src/devops_cli/roadmap/brain_index.py`, `src/devops_cli/commands/brain.py`.
- A wrong list `service.repos` on the endpoint starts no alert through this call. `brain list`, `brain digest` and `brain show` already count no `error` in that case.

## Feasibility

Read on 2026-12-26 on f1169ded4. The new case of `test_an_argument_that_the_command_refuses_counts_as_refused` failed with `'error' == 'refused'`.

## Existing Tool Considered

None: `ValidationError` already carries an exit code, and the endpoint already reads exit code 2 as `refused`.
